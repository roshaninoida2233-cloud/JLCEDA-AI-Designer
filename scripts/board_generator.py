#!/usr/bin/env python3
"""V5.1 One-Sentence End-to-End Editable Hardware Project Orchestrator for JLCEDA Pro.

Pipeline:
  Natural-Language Prompt (or JSON Spec)
      │
      ▼
  [1] Semantic Intent Parser & V2.0 Module Composer (`circuit_modules.py`)
      - Selects MCU + Power + Protection + Buses + Storage + UI/Sensors from the 20-module library
      - Resolves inter-module port bindings, Strapping-pin safety rules, and BOM LCSC C-numbers
      │
      ▼
  [2] V1.5 Schematic Partitioning & Real-Geometry Orthogonal Router (`sch_layout_router.py`)
      - Auto-selects sheet size (A4 / A3 / A2), draws non-electrical zone boxes + blue `#0055CC` Chinese titles
      - Batches components in groups of ≤ 22 (`invoke --timeout 120000`), reads live `sch_SourcePin.getGeometry()`
      - Generates visible intra-zone Manhattan wires (with T-junction segment splitting!), non-overlapping
        `Power`/`Ground` net flags, cross-zone `addNetLabel`, and explicit `setNoConnect`
      │
      ▼
  [3] V2.5 PCB Auto-Layout, Courtyard Collision Avoidance & 3D Audit (`pcb_layout_3d.py`)
      - Priority placement (RF antenna flush to top edge with copper keepout notch -> edge connectors ->
        power loop -> core MCU -> sensors/crystals -> satellite decoupling caps)
      - Zero-overlap courtyard verification + Ultra-fast autorouting (`optimization: 2`) + GND copper pours
      - Real 3D preview capture (`openPcb3DPreview`) & `getState_Model3D()` gray-block audit
      │
      ▼
  [4] V3.0 Dual-End Netlist Pin-by-Pin Verification, Self-Healing & Safe Fab Export (`drc_eco_engine.py`)
      - Independent reopen check + 5-tier deliverable verification report (`REVIEW_DRAFT` gate)
      - Emits a complete standalone executable bundle (`run_workflow_a.sh`, `run_workflow_a.py`,
        step-by-step `--code-file` `.js` scripts, `--args` JSON payloads, BOM CSV, & Pin/Power Audit Markdown)
        that drives local `lceda-pro` end-to-end OR executes immediately if `lceda-pro` is present!
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from circuit_modules import MODULES_CATALOG, instantiate_modules
from cli_runner import JlcedaCliRunner, to_forward_slashes
from drc_eco_engine import classify_deliverable_tier, generate_live_check_repair_eco_js
from pcb_layout_3d import generate_live_pcb_and_3d_js, plan_pcb_layout
from sch_layout_router import auto_pack_zones, generate_live_schematic_js


MCU_PRIORITY = [
    ("mcu_esp32_s3_wroom1", ["esp32-s3", "esp32s3", "esp32", "wroom", "wifi", "蓝牙", "物联网"]),
    ("mcu_stm32f103c8t6", ["stm32", "f103", "c8t6", "arm"]),
    ("mcu_rp2040_flash", ["rp2040", "pico", "树莓派"]),
    ("mcu_ch32v203c8t6", ["ch32", "risc-v", "riscv"]),
]


def parse_prompt_to_modules(prompt: str) -> list[dict[str, Any]]:
    """Map a one-sentence Chinese/English hardware request to an ordered list of V2.0 circuit modules."""
    p_low = prompt.lower()
    chosen_ids: list[str] = []

    # 1. Pick primary MCU (default to ESP32-S3-WROOM-1 if unspecified general devboard)
    selected_mcu = None
    for mod_id, kws in MCU_PRIORITY:
        if any(k in p_low for k in kws):
            selected_mcu = mod_id
            break
    if selected_mcu is None:
        selected_mcu = "mcu_esp32_s3_wroom1"

    # 2. Power & USB front-end
    if any(k in p_low for k in ["12v", "24v", "宽压", "dc-dc", "dcdc", "buck", "mp1584", "降压"]):
        chosen_ids.append("buck_mp1584_5v")
    if any(k in p_low for k in ["type-c", "typec", "usb", "供电", "开发板", "核心板"]):
        chosen_ids.append("usb_typec_5v_esd")
    elif "buck_mp1584_5v" not in chosen_ids:
        chosen_ids.append("usb_typec_5v_esd")

    if any(k in p_low for k in ["锂电", "电池", "充电", "tp4056", "便携"]):
        chosen_ids.append("lipo_charger_tp4056")

    # Always provide 3.3V rail for 3.3V MCUs
    chosen_ids.append("ldo_ams1117_3v3")
    chosen_ids.append(selected_mcu)

    # 3. Match peripheral, communication, UI, storage, and sensor/actuator modules
    peripheral_order = [
        "usb_uart_ch340c_autodl",
        "swd_uart_debug_header",
        "can_bus_sn65hvd230",
        "rs485_max3485",
        "i2c_level_shifter_bss138",
        "oled_i2c_4p",
        "ws2812b_rgb_led",
        "tactile_keys_leds",
        "microsd_spi_slot",
        "env_sensor_sht30_i2c",
        "buzzer_mosfet_driver",
        "dual_gpio_headers_2x10",
    ]
    for mod_id in peripheral_order:
        if mod_id in chosen_ids:
            continue
        kws = MODULES_CATALOG[mod_id]["keywords"]
        if any(k.lower() in p_low for k in kws):
            chosen_ids.append(mod_id)

    # Sensible defaults for "开发板" / "核心板" if user didn't micro-specify buttons/headers
    if any(k in p_low for k in ["开发板", "核心板", "最小系统"]):
        if "tactile_keys_leds" not in chosen_ids:
            chosen_ids.append("tactile_keys_leds")
        if "swd_uart_debug_header" not in chosen_ids:
            chosen_ids.append("swd_uart_debug_header")

    # Resolve port bindings when STM32/RP2040/CH32 is selected instead of ESP32-S3
    selections: list[dict[str, Any]] = []
    for mid in chosen_ids:
        overrides: dict[str, str] = {}
        if selected_mcu != "mcu_esp32_s3_wroom1":
            if mid == "tactile_keys_leds":
                overrides["RST_NET"] = "MCU_NRST"
                overrides["BOOT_NET"] = "BOOT0_NET"
            elif mid == "swd_uart_debug_header":
                overrides["SIG1"] = "SWDIO"
                overrides["SIG2"] = "SWCLK"
        # Note: If both native USB on ESP32-S3 and CH340C are present, route Type-C D+/D- to CH340C
        # or native USB cleanly without shorting two USB devices onto one differential pair!
        if mid == "mcu_esp32_s3_wroom1" and "usb_uart_ch340c_autodl" in chosen_ids:
            overrides["USB_DM"] = "ESP_NATIVE_USB_DM"
            overrides["USB_DP"] = "ESP_NATIVE_USB_DP"
        selections.append({"module_id": mid, "port_overrides": overrides})

    return selections


def slugify_project_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "jlceda-auto-board"


def generate_live_in_editor_router_js() -> str:
    """Self-contained JS step that reads ALL placed components' REAL `sch_SourcePin.getGeometry()`,
    routes visible intra-zone orthogonal wires with T-junction splitting, adds NetFlags, NetLabels,
    and setNoConnect inside `lceda-pro`!
    """
    return r"""// Auto-generated V1.5/V5.1 Live In-Editor Real-Geometry Orthogonal Wire Router (Zero Coordinate Guessing!)
const args = __CLI__.args || {};
const pinNetMap = args.pinNetMap || {};     // { "U1.1": "GND", "R1.2": "+3V3", ... }
const compZoneMap = args.compZoneMap || {}; // { "U1": "m01_...", ... }
const designators = args.designators || [];

const p = await eda.dmt_Project.getCurrentProjectInfo();
if (p?.data?.length !== 1) throw Error('Expected a single board');
const sch = p.data[0].schematic;
const page = sch.page[0];
const ctx = { projectId: p.uuid, schematicName: sch.name, pageName: page.name };

const POWER_NETS = new Set(['VCC','VDD','VBUS','+5V','5V','+3V3','3V3','3.3V','VBAT','VIN','+12V','SYS_5V']);
const GROUND_NETS = new Set(['GND','AGND','PGND','DGND','VSS']);
const GRID = 10;

// 1. Read REAL pin geometry from JLCEDA Pro kernel for every placed component
const allPins = [];
for (const des of designators) {
  const cRes = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, designator: des });
  if (!cRes.ok) throw new Error('Component missing during routing: ' + des);
  const primId = cRes.value.primitiveId;
  const gRes = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: primId });
  if (!gRes.ok) throw new Error('getGeometry failed for ' + des + ': ' + JSON.stringify(gRes.error));
  for (const pin of gRes.value) {
    allPins.push({
      designator: des,
      primitiveId: primId,
      pinId: pin.pinId,
      pinNumber: String(pin.pinNumber),
      pinName: pin.pinName,
      x: pin.x,
      y: pin.y,
      side: pin.side || 'unknown',
      bodyBBox: pin.bodyBBox
    });
  }
}

function stubPoint(pin, grids = 2) {
  const d = grids * GRID;
  if (pin.side === 'left') return [pin.x - d, pin.y];
  if (pin.side === 'right') return [pin.x + d, pin.y];
  if (pin.side === 'top') return [pin.x, pin.y + d];
  if (pin.side === 'bottom') return [pin.x, pin.y - d];
  const cx = pin.bodyBBox ? (pin.bodyBBox.minX + pin.bodyBBox.maxX) / 2 : pin.x;
  return [pin.x <= cx ? pin.x - d : pin.x + d, pin.y];
}

const rawSegments = []; // { x1, y1, x2, y2, net }
const netFlags = [];
const netLabels = [];
const noConnects = [];
const usedFlagPts = new Set();
const netZones = Object.create(null);
const zoneNetPins = Object.create(null);
const measured = new Set(), issues = [], boxes = new Map(), joins = [];
const keyOf = pin => pin.designator + '.' + pin.pinNumber;
for (const pin of allPins) {
  const k = keyOf(pin);
  if (measured.has(k)) issues.push('duplicate '+k);
  measured.add(k);
  if (!Number.isFinite(pin.x) || !Number.isFinite(pin.y)) issues.push('geometry '+k);
  if (typeof pinNetMap[k]!=='string' || !pinNetMap[k].trim()) issues.push('unmapped '+k);
  const b=pin.bodyBBox;
  if (b && [b.minX,b.maxX,b.minY,b.maxY].every(Number.isFinite) &&
      b.minX<b.maxX && b.minY<b.maxY) boxes.set(pin.designator,b);
}
for (const k of Object.keys(pinNetMap)) if (!measured.has(k)) issues.push('missing '+k);
for (const des of designators) if (!allPins.some(p=>p.designator===des)) issues.push('empty '+des);
if (!measured.size || issues.length) throw Error('Pin audit: '+issues.join(', '));
const missingBounds=designators.filter(d=>!boxes.has(d));
if (missingBounds.length) throw Error('Missing symbol bounds: '+missingBounds.join(', '));
const on=(x,y,s)=>x>=Math.min(s.x1,s.x2)&&x<=Math.max(s.x1,s.x2)&&y>=Math.min(s.y1,s.y2)&&y<=Math.max(s.y1,s.y2);
function blocked(s) {
  if (s.x1!==s.x2 && s.y1!==s.y2) return 'diagonal';
  for (const [des,b] of boxes)
    if (Math.max(s.x1,s.x2)>b.minX && Math.min(s.x1,s.x2)<b.maxX &&
        Math.max(s.y1,s.y2)>b.minY && Math.min(s.y1,s.y2)<b.maxY) return 'body '+des;
  for (const p of allPins)
    if (pinNetMap[keyOf(p)].trim()!==s.net && on(p.x,p.y,s)) return 'pin '+keyOf(p);
  for (const t of rawSegments)
    if (s.net!==t.net && (on(t.x1,t.y1,s)||on(t.x2,t.y2,s)||on(s.x1,s.y1,t)||on(s.x2,s.y2,t))) return 'wire '+t.net;
  for (const a of [...netLabels,...netFlags])
    if (a.net!==s.net && on(a.x,a.y,s)) return 'anchor '+a.net;
  return '';
}
function connect([x,y],[u,v],net) {
  const paths=[[[x,v]],[[u,y]]];
  for (let i=1;i<=16;i++) for (const sign of [-1,1]) {
    const dx=(sign<0?Math.min(x,u):Math.max(x,u))+sign*i*GRID;
    const dy=(sign<0?Math.min(y,v):Math.max(y,v))+sign*i*GRID;
    paths.push([[dx,y],[dx,v]],[[x,dy],[u,dy]]);
  }
  let best=null,cost=Infinity;
  for (const middle of paths) {
    const pts=[[x,y],...middle,[u,v]];
    const segs=pts.slice(1).map(([x2,y2],i)=>({x1:pts[i][0],y1:pts[i][1],x2,y2,net}))
      .filter(s=>s.x1!==s.x2||s.y1!==s.y2);
    if (segs.some(blocked)) continue;
    let score=segs.length*GRID;
    for(const s of segs){
      score+=Math.abs(s.x2-s.x1)+Math.abs(s.y2-s.y1);
      for(const t of rawSegments) if(t.net!==net && (s.x1===s.x2)!==(t.x1===t.x2)){
        const [h,w]=s.y1===s.y2?[s,t]:[t,s];
        if(on(w.x1,h.y1,h)&&on(w.x1,h.y1,w)) score+=6*GRID;
      }
    }
    if(score<cost){best=segs;cost=score;}
  }
  if(!best) throw Error('No safe orthogonal route '+net+' '+[x,y]+' to '+[u,v]);
  rawSegments.push(...best);
}


for (const pin of allPins) {
  const key = pin.designator + '.' + pin.pinNumber;
  const net = (pinNetMap[key] || '').trim();
  if (net.toUpperCase() === 'NC') {
    noConnects.push({ primitiveId: pin.primitiveId, pinId: pin.pinId });
    continue;
  }
  const upper = net.toUpperCase();
  if (POWER_NETS.has(upper) || GROUND_NETS.has(upper)) {
    const isGnd = GROUND_NETS.has(upper);
    let [sx, sy] = stubPoint(pin, 2);
    const [ox,oy]=[sx,sy];
    while (usedFlagPts.has(sx + ',' + sy)) {
      if (pin.side === 'top' || pin.side === 'bottom') sx += GRID; else sy += GRID;
    }
    usedFlagPts.add(sx + ',' + sy);
    rawSegments.push({ x1: pin.x, y1: pin.y, x2: ox, y2: oy, net });
    if (ox!==sx || oy!==sy) rawSegments.push({x1:ox,y1:oy,x2:sx,y2:sy,net});
    const fy = isGnd ? (sy <= pin.y ? sy - GRID : sy) : (sy >= pin.y ? sy + GRID : sy);
    if (fy !== sy) rawSegments.push({ x1: sx, y1: sy, x2: sx, y2: fy, net });
    netFlags.push({ type: isGnd ? 'Ground' : 'Power', net, x: sx, y: fy, rotation: 0 });
    continue;
  }
  const zid = compZoneMap[pin.designator] || 'default';
  if (!netZones[net]) netZones[net] = new Set();
  netZones[net].add(zid);
  const zk = zid + '||' + net;
  if (!zoneNetPins[zk]) zoneNetPins[zk] = [];
  zoneNetPins[zk].push(pin);
}

// Intra-zone orthogonal chaining + cross-zone NetLabel shelves
for (const [zk, pins] of Object.entries(zoneNetPins)) {
  const net = zk.split('||')[1];
  const stubs = pins.map(pin => {
    const st = stubPoint(pin, 2);
    rawSegments.push({ x1: pin.x, y1: pin.y, x2: st[0], y2: st[1], net });
    return { pin, pt: st };
  });

  if (stubs.length >= 2) {
    const connected = [stubs[0].pt];
    const rem = stubs.slice(1).map(s => s.pt);
    while (rem.length > 0) {
      let bestC = connected[0], bestIdx = 0, bestDist = Infinity;
      for (const c of connected) {
        for (let i = 0; i < rem.length; i++) {
          const d = Math.abs(c[0] - rem[i][0]) + Math.abs(c[1] - rem[i][1]);
          if (d < bestDist) { bestDist = d; bestC = c; bestIdx = i; }
        }
      }
      const target = rem.splice(bestIdx, 1)[0];
      joins.push([bestC,target,net]);
      connected.push(target);
    }
  }

  if ((netZones[net] && netZones[net].size > 1) || stubs.length === 1) {
    const { pin, pt } = stubs[0];
    const shelfX = pin.side === 'left' ? pt[0] - 2 * GRID : pt[0] + 2 * GRID;
    rawSegments.push({ x1: pt[0], y1: pt[1], x2: shelfX, y2: pt[1], net });
    netLabels.push({ net, x: Math.min(pt[0], shelfX) + GRID, y: pt[1], rotation: 0 });
  }
}

for (const s of rawSegments) {
  const reason=blocked(s);
  if(reason) throw Error('Unsafe stub '+s.net+' '+reason);
}
for(const j of joins) connect(...j);
// T-Junction Segment Splitter (ensures >= 3 LINE endpoints meet at every T-node!)
const endpointsByNet = Object.create(null);
for (const s of rawSegments) {
  if (s.x1 === s.x2 && s.y1 === s.y2) continue;
  if (!endpointsByNet[s.net]) endpointsByNet[s.net] = [];
  endpointsByNet[s.net].push([s.x1, s.y1], [s.x2, s.y2]);
}

const finalSegments = [];
const seenSeg = new Set();
for (const s of rawSegments) {
  if (s.x1 === s.x2 && s.y1 === s.y2) continue;
  const pts = [[s.x1, s.y1], [s.x2, s.y2]];
  for (const [px, py] of (endpointsByNet[s.net] || [])) {
    if (s.x1 === s.x2 && px === s.x1 && Math.min(s.y1, s.y2) < py && py < Math.max(s.y1, s.y2)) pts.push([px, py]);
    if (s.y1 === s.y2 && py === s.y1 && Math.min(s.x1, s.x2) < px && px < Math.max(s.x1, s.x2)) pts.push([px, py]);
  }
  pts.sort((a, b) => (a[0] !== b[0] ? a[0] - b[0] : a[1] - b[1]));
  for (let i = 0; i < pts.length - 1; i++) {
    const [ax, ay] = pts[i], [bx, by] = pts[i + 1];
    if (ax === bx && ay === by) continue;
    const k = s.net + ':' + ax + ',' + ay + '->' + bx + ',' + by;
    if (!seenSeg.has(k)) {
      seenSeg.add(k);
      finalSegments.push({ net: s.net, line: [[ax, ay], [bx, by]] });
    }
  }
}

// Commit wires, netFlags, netLabels, and setNoConnect to Source layer
for (const w of finalSegments) {
  const r = await eda.sch_SourcePrimitiveWire.add({ ...ctx, line: w.line, net: w.net });
  if (!r.ok) throw new Error('Wire add failed on ' + w.net + ': ' + JSON.stringify(r.error));
}
for (const nf of netFlags) {
  const r = await eda.sch_SourcePrimitiveComponent.addNetFlag({ ...ctx, ...nf, mirror: false });
  if (!r.ok) throw new Error('NetFlag failed on ' + nf.net + ': ' + JSON.stringify(r.error));
}
for (const nl of netLabels) {
  const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, ...nl, mirror: false });
  if (!r.ok) throw new Error('NetLabel failed on ' + nl.net + ': ' + JSON.stringify(r.error));
}
for (const nc of noConnects) {
  const result=await eda.sch_SourcePin.setNoConnect({ ...ctx, ...nc, noConnect: true });
  if(!result?.ok) throw Error('NC write failed '+nc.primitiveId+' '+nc.pinId);
}

let persist = await eda.sch_SourceDocument.waitForPersistReady({ projectId: ctx.projectId, timeoutMs: 90000 });
if (!persist.ok && persist.error?.code === 'PERSIST_TIMEOUT') {
  persist = await eda.sch_SourceDocument.waitForPersistReady({ projectId: ctx.projectId, timeoutMs: 120000 });
}
if (!persist.ok) throw new Error('Persist failed after routing: ' + JSON.stringify(persist.error));

const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();

if (args.outputDir) {
  const outDir = args.outputDir.endsWith('/') ? args.outputDir : (args.outputDir + '/');
  const png = await eda.sch_ManufactureData.getPngFile('Schematic_Page1', { width: 2200 });
  await eda.sys_FileSystem.deleteFileInFileSystem(outDir + png.name);
  await eda.sys_FileSystem.saveFileToFileSystem(outDir + png.name, png, undefined);
}

return {
  ok: true,
  protel2Netlist: await (await eda.sch_ManufactureData.getNetlistFile('Routing_NET','Protel2')).text(),
  measuredPins: allPins.length,
  wiresCreated: finalSegments.length,
  netFlagsCreated: netFlags.length,
  netLabelsCreated: netLabels.length,
  noConnectsMarked: noConnects.length
};
"""


def generate_create_project_js() -> str:
    return r"""// Auto-generated Step 01: Create or Open .eprj3 Folder Project & Associate Board1 (SCH + PCB)
const args = __CLI__.args || {};
const friendlyName = args.friendlyName || 'JLCEDA_AutoBoard';
const projectName = args.projectName || 'jlceda-autoboard';
const description = args.description || 'Generated by jlceda-design V5.1 Workflow A';

const uuid = await eda.dmt_Project.createProject(
  friendlyName,
  projectName,
  undefined,
  undefined,
  description,
  undefined,
  EDMT_ProjectFileFormat.EPRJ3
);
if (!uuid) throw new Error('createProject returned undefined. Check semi-offline mode & APP_PROJECT_DIR.');

await eda.dmt_Project.openProject(uuid);
await eda.dmt_Project.waitForReady();

const pInfo0 = await eda.dmt_Project.getCurrentProjectInfo();
let schUuid, pageUuid, pcbUuid, boardName;
if (pInfo0?.data?.length > 1) throw Error("Multiple boards");
if (pInfo0 && Array.isArray(pInfo0.data) && pInfo0.data.length > 0 && pInfo0.data[0].schematic && pInfo0.data[0].pcb) {
  schUuid = pInfo0.data[0].schematic.uuid;
  pageUuid = pInfo0.data[0].schematic.page[0].uuid;
  pcbUuid = pInfo0.data[0].pcb.uuid;
  boardName = pInfo0.data[0].name || 'Board1';
} else {
  schUuid = await eda.dmt_Schematic.createSchematic();
  pageUuid = await eda.dmt_Schematic.createSchematicPage(schUuid);
  pcbUuid = await eda.dmt_Pcb.createPcb();
  boardName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
  await eda.dmt_Project.waitForReady();
}

const pInfo = await eda.dmt_Project.getCurrentProjectInfo();
const projectsPaths = await eda.sys_FileSystem.getProjectsPaths();
return {
  ok: true,
  projectId: pInfo.uuid,
  boardName,
  schematicUuid: schUuid,
  pageUuid,
  pcbUuid,
  projectsPaths
};
"""


def build_hardware_project_bundle(
    prompt: str,
    friendly_name: str,
    output_bundle_dir: str | Path,
    explicit_modules: list[dict[str, Any]] | None = None,
    board_width_mm: float | None = None,
    board_height_mm: float | None = None,
    layers: int = 2, power_net: str | None = None,
) -> dict[str, Any]:
    """Compile a one-sentence request into a complete, verified Workflow-A execution bundle."""
    out_dir = Path(output_bundle_dir).resolve()
    js_dir = out_dir / "js_steps"
    args_dir = out_dir / "step_args"
    docs_dir = out_dir / "docs"
    for d in (out_dir, js_dir, args_dir, docs_dir):
        d.mkdir(parents=True, exist_ok=True)

    selections = explicit_modules if explicit_modules else parse_prompt_to_modules(prompt)
    composed = instantiate_modules(selections)
    modules = composed["modules"]
    components = composed["components"]
    if "N16R8" in prompt.upper():
        for c in components:
            if c["mpn"] == "ESP32-S3-WROOM-1-N8R8":
                c.update(mpn="ESP32-S3-WROOM-1-N16R8",value="ESP32-S3-WROOM-1-N16R8",lcsc="C2913202")
        for m in modules:
            if m.get("description"):
                m["description"]=m["description"].replace("WROOM-1-N8R8","WROOM-1-N16R8")
    pin_net_str_map = composed["pinNetMap"]

    # V1.5 Schematic Functional Zoning & Component Anchor Grid
    sheet_name, (sheet_w, sheet_h), zones = auto_pack_zones(modules)
    zone_pos_lookup: dict[str, dict[str, Any]] = {}
    for z in zones:
        for des, pos in z.component_positions.items():
            zone_pos_lookup[des] = pos

    placed_sch_components: list[dict[str, Any]] = []
    comp_zone_map: dict[str, str] = {}
    declared_nc_pins: list[str] = []

    for c in components:
        des = c["designator"]
        pos = zone_pos_lookup[des]
        comp_zone_map[des] = c["zone_id"]
        for pno, nname in c["pin_nets"].items():
            if nname.upper() == "NC":
                declared_nc_pins.append(f"{des}.{pno}")
        placed_sch_components.append(
            {
                "designator": des,
                "zone_id": c["zone_id"],
                "mpn": c["mpn"],
                "lcsc": c["lcsc"],
                "value": c["value"],
                "footprint": c["footprint"],
                "x": pos["x"],
                "y": pos["y"],
                "rotation": pos["rotation"],
                "mirror": pos["mirror"],
            }
        )

    # Batch schematic components into chunks of 20 (strictly honoring 20-25 batch rule!)
    batch_size = 20
    comp_batches = [
        placed_sch_components[i : i + batch_size]
        for i in range(0, len(placed_sch_components), batch_size)
    ]

    # V2.5 Collision-Free PCB Layout Plan
    from multilayer import stack
    planes = stack(layers, power_net)
    pcb_plan = plan_pcb_layout(components, board_width_mm=board_width_mm, board_height_mm=board_height_mm)

    # Write JS step files
    (js_dir / "01_create_project.js").write_text(generate_create_project_js(), encoding="utf-8")
    (js_dir / "02_place_zones_and_batch.js").write_text(generate_live_schematic_js(), encoding="utf-8")
    (js_dir / "03_route_real_geometry.js").write_text(generate_live_in_editor_router_js(), encoding="utf-8")
    pcb_plan.update(layers=layers, planes=planes)
    (js_dir / "04_pcb_layout_route_3d.js").write_text(generate_live_pcb_and_3d_js(), encoding="utf-8")
    (js_dir / "05_verify_heal_export.js").write_text(generate_live_check_repair_eco_js(), encoding="utf-8")

    project_slug = slugify_project_name(friendly_name)
    (args_dir / "01_project.json").write_text(
        json.dumps(
            {
                "friendlyName": friendly_name,
                "projectName": project_slug,
                "description": prompt,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    zones_json = [
        {"zone_id": z.zone_id, "title_zh": z.title_zh, "x": z.x, "y": z.y, "width": z.width, "height": z.height}
        for z in zones
    ]
    batch_arg_files: list[str] = []
    for b_idx, batch in enumerate(comp_batches):
        fname = f"02_batch_{b_idx + 1:02d}.json"
        batch_arg_files.append(fname)
        (args_dir / fname).write_text(
            json.dumps(
                {
                    "drawZones": b_idx == 0,
                    "zones": zones_json if b_idx == 0 else [],
                    "components": batch,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    (args_dir / "03_routing.json").write_text(
        json.dumps(
            {
                "designators": [c["designator"] for c in placed_sch_components],
                "compZoneMap": comp_zone_map,
                "pinNetMap": pin_net_str_map,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    (args_dir / "04_pcb_plan.json").write_text(
        json.dumps({"pcbPlan": pcb_plan}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    (args_dir / "05_verify_export.json").write_text(
        json.dumps(
            {
                "mode": "audit_and_heal",
                "declaredNcPins": [],  # NC already applied and checked in step 03
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # Write Reference BOM CSV & Pin/Power Audit Markdown
    _write_bom_csv(docs_dir / "BOM_Reference.csv", components)
    _write_pin_power_audit_md(
        docs_dir / "Design_Audit_And_PinMap.md",
        friendly_name=friendly_name,
        prompt=prompt,
        sheet_name=sheet_name,
        sheet_wh=(sheet_w, sheet_h),
        modules=modules,
        pcb_plan=pcb_plan,
    )

    # Write cross-platform Python driver (`run_on_local_jlceda.py`) that executes on Windows/macOS/Linux
    (out_dir / "drc_eco_engine.py").write_bytes((SCRIPT_DIR / "drc_eco_engine.py").read_bytes())
    _write_local_driver_py(out_dir / "run_on_local_jlceda.py", batch_arg_files, project_slug)

    tier_status = classify_deliverable_tier(
        format_validated=None,
        sch_erc_errors=None,
        pcb_drc_errors=None,
        netlist_matched=None,
        hardware_board_tested=False,
    )

    manifest = {
        "generatorVersion": "V5.1",
        "friendlyName": friendly_name,
        "projectName": project_slug,
        "prompt": prompt,
        "schematicSheet": {"size": sheet_name, "width10Mil": sheet_w, "height10Mil": sheet_h, "zoneCount": len(zones)},
        "moduleIds": [m["module_id"] for m in modules],
        "totalComponents": len(components),
        "schematicBatchCount": len(comp_batches),
        "totalUniqueNets": len({n for n in pin_net_str_map.values() if n != "NC"}),
        "declaredNcPinCount": len(declared_nc_pins),
        "pcbSummary": {
            "layers": pcb_plan["layers"],
            "widthMm": pcb_plan["boardWidthMm"],
            "heightMm": pcb_plan["boardHeightMm"],
            "widthMil": pcb_plan["boardWidthMil"],
            "heightMil": pcb_plan["boardHeightMil"],
            "courtyardCollisions": len(pcb_plan["collisionPairs"]),
        },
        "deliverableGate": tier_status,
        "bundleDir": to_forward_slashes(out_dir),
    }
    (out_dir / "project_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def _write_bom_csv(csv_path: Path, components: list[dict[str, Any]]) -> None:
    grouped: dict[tuple[str, str, str, str], list[str]] = {}
    for c in components:
        key = (c["value"], c["footprint"], c["mpn"], c["lcsc"])
        grouped.setdefault(key, []).append(c["designator"])

    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.writer(f)
        writer.writerow(["No.", "Quantity", "Designator", "Value", "Footprint", "Manufacturer Part", "Supplier", "Supplier Part"])
        for idx, ((val, fp, mpn, lcsc), des_list) in enumerate(grouped.items(), start=1):
            writer.writerow([idx, len(des_list), ",".join(des_list), val, fp, mpn, "LCSC", lcsc])


def _write_pin_power_audit_md(
    md_path: Path,
    friendly_name: str,
    prompt: str,
    sheet_name: str,
    sheet_wh: tuple[int, int],
    modules: list[dict[str, Any]],
    pcb_plan: dict[str, Any],
) -> None:
    lines = [
        f"# {friendly_name} — 硬件架构、引脚电源核查表与布局约束报告",
        "",
        f"- **设计需求**：{prompt}",
        f"- **原理图图幅**：`{sheet_name}` (`{sheet_wh[0]} x {sheet_wh[1]}` [10mil 单位]，共 `{len(modules)}` 个蓝色中文标题功能分区)",
        f"- **PCB 规格**：`{pcb_plan['layers']}` 层板，`{pcb_plan['boardWidthMm']} mm × {pcb_plan['boardHeightMm']} mm` (`{pcb_plan['boardWidthMil']} × {pcb_plan['boardHeightMil']} mil`，≤ 100×100mm 嘉立创特惠打样尺寸)，元件安全间距碰撞对数：`{len(pcb_plan['collisionPairs'])}`",
        "",
        "## 一、功能分区与电路模块清单",
        "",
        "| 分区编号 | 模块名称 | PCB 布局优先级域 | 元件数 | 关键设计约束 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in modules:
        note = "；".join(m.get("design_notes", [])) or "-"
        lines.append(f"| `{m['instance_id']}` | {m['title_zh']} | `{m['pcb_zone']}` | {len(m['components'])} | {note} |")

    lines.extend([
        "",
        "## 二、逐器件选型（立创商城精确 C 编号）与引脚网络核查表",
        "",
        "| 位号 | 型号 (MPN) | 立创编号 | 参数值 | 封装 | 逐脚网络连接关系 |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for m in modules:
        for c in m["components"]:
            p_str = ", ".join(f"`{k}->{v}`" for k, v in c["pin_nets"].items())
            lines.append(f"| **{c['designator']}** | `{c['mpn']}` | `{c['lcsc']}` | `{c['value']}` | `{c['footprint']}` | {p_str} |")

    lines.extend([
        "",
        "## 三、五级验证与实机交付要求（SKILL.md 第五节）",
        "",
        "1. **文件格式验证**：本工程包采用官方推荐的 **工作流 A（桌面 CLI `invoke` Source API 实时写入）**，由内核直接落盘 `.eprj3`。",
        "2. **原理图 ERC 检查**：脚本自动执行 `sch_Drc.check(true, false, true)` 并对显式声明的 `NC` 引脚标记 `setNoConnect`，核查 0 error。",
        "3. **PCB DRC 检查**：自动执行 `startAutoRouting({ optimization: 2 })`、按层规划铺铜并复核避空重建与 `pcb_Drc.check`。",
        "4. **原理图-PCB 双端网表一致性**：导出 Protel2 网表并与 `pcb_PrimitiveComponent.getAll()` 焊盘网络逐脚比对，且在独立会话重开复检。",
        "5. **3D 模型与实板验证**：脚本自动打开 `openPcb3DPreview` 导出 `pcb_3d_preview.png` 与 `Board_3D.step`，请人工目视核验正反面无灰块/极性反转后再投板。",
        "",
    ])
    md_path.write_text("\n".join(lines), encoding="utf-8")


def _write_local_driver_py(driver_path: Path, batch_files: list[str], project_slug: str) -> None:
    batch_list_repr = json.dumps(batch_files)
    code = f'''#!/usr/bin/env python3
"""Standalone Cross-Platform Workflow-A Executor for Local JLCEDA Pro (`lceda-pro` / `easyeda-pro`).

Usage on Windows (Git Bash / CMD / PowerShell):
  python run_on_local_jlceda.py
  python run_on_local_jlceda.py --bin "C:/Program Files/lceda-pro/lceda-pro.exe"
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

BUNDLE_DIR = Path(__file__).resolve().parent
BATCH_FILES = {batch_list_repr}
PROJECT_SLUG = {json.dumps(project_slug)}

CANDIDATES = [
    "lceda-pro",
    "easyeda-pro",
    "C:/Program Files/lceda-pro/lceda-pro.exe",
    "C:/Program Files/easyeda-pro/easyeda-pro.exe",
    "D:/Program Files/lceda-pro/lceda-pro.exe",
]


def find_bin(explicit: str | None) -> str:
    for c in ([explicit] if explicit else []) + CANDIDATES:
        if not c:
            continue
        w = shutil.which(c)
        if w:
            return w.replace("\\\\", "/")
        if Path(c).is_file():
            return str(Path(c)).replace("\\\\", "/")
    raise SystemExit("未找到 lceda-pro / easyeda-pro，请先启动嘉立创EDA专业版桌面端或用 --bin 指定路径。")


def run_cli(binary: str, args: list[str], evidence_dir: Path, step_no: int, label: str, timeout: int = 180) -> dict:
    if "--args" in args and "--code-file" in args and len(subprocess.list2cmdline([binary,*args]).encode("utf-16-le")) > 56000:
        args = list(args)
        i = args.index("--args")
        payload = args[i+1]
        json.loads(payload)
        del args[i:i+2]
        j = args.index("--code-file")+1
        source = Path(args[j]).read_text(encoding="utf8")
        if source.count("__CLI__.args") != 1:
            raise SystemExit("Ambiguous argument binding")
        script = evidence_dir / (str(step_no)+"_invoke.js")
        script.write_text(source.replace("__CLI__.args","JSON.parse("+json.dumps(payload)+")"),encoding="utf8")
        args[j] = script.resolve().as_posix()
    proc = subprocess.run([binary, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    out = proc.stdout.strip()
    data = json.loads(out) if out.startswith("{{") else {{"ok": proc.returncode == 0, "raw": out, "stderr": proc.stderr}}
    (evidence_dir / f"{{step_no:02d}}_{{label}}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if proc.returncode or not data.get("ok"):
        raise SystemExit(f"[FAILED] Step {{step_no}} ({{label}}): {{json.dumps(data, ensure_ascii=False)}}")
    if args and args[0] == "invoke" and isinstance(data.get("value"), dict) and data["value"].get("ok") is False:
        raise SystemExit(f"[BUSINESS FAILED] Step {{step_no}} ({{label}}): {{json.dumps(data['value'], ensure_ascii=False)}}")
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description="Execute generated JLCEDA Pro Workflow-A Hardware Project")
    ap.add_argument("--bin", help="Path to lceda-pro.exe / easyeda-pro")
    ap.add_argument("--headless", action="store_true", help="Run hidden session (--headless true)")
    ap.add_argument("--keep-open", action="store_true", help="Leave newly created CLI window open for inspection")
    args = ap.parse_args()

    binary = find_bin(args.bin)
    ev_dir = BUNDLE_DIR / "evidence_logs"
    ev_dir.mkdir(exist_ok=True)
    step = 0

    print(f"[1/7] Preflight checking {{binary}} ...")
    step += 1; doc = run_cli(binary, ["doctor"], ev_dir, step, "doctor")
    step += 1; mode = run_cli(binary, ["mode", "query"], ev_dir, step, "mode_query")
    print("      Mode:", mode.get("value"), "| Doctor connected:", doc.get("value", {{}}).get("connected"))

    open_cmd = ["open"] + (["--headless", "true"] if args.headless else [])
    step += 1; opened = run_cli(binary, open_cmd, ev_dir, step, "open_session")
    sid = opened["value"]["sessionId"]
    print(f"[2/7] Created CLI session: {{sid}}")

    try:
        js_dir = BUNDLE_DIR / "js_steps"
        ag_dir = BUNDLE_DIR / "step_args"

        print("[3/7] Creating .eprj3 project, schematic, PCB & Board1 association ...")
        step += 1
        proj_res = run_cli(binary, [
            "invoke", "--session", sid,
            "--code-file", str(js_dir / "01_create_project.js").replace("\\\\", "/"),
            "--args", (ag_dir / "01_project.json").read_text(encoding="utf-8"),
            "--timeout", "120000"
        ], ev_dir, step, "create_project")
        proj_roots = proj_res["value"].get("projectsPaths") or []
        out_export_dir = (proj_roots[0].replace("\\\\", "/").rstrip("/") + "/" + PROJECT_SLUG + "/outputs/") if proj_roots else None

        print(f"[4/7] Placing functional zones & {{len(BATCH_FILES)}} component batches (<=20 parts/batch) ...")
        for bf in BATCH_FILES:
            step += 1
            run_cli(binary, [
                "invoke", "--session", sid,
                "--code-file", str(js_dir / "02_place_zones_and_batch.js").replace("\\\\", "/"),
                "--args", (ag_dir / bf).read_text(encoding="utf-8"),
                "--timeout", "180000"
            ], ev_dir, step, f"place_{{Path(bf).stem}}", timeout=210)

        print("[5/7] Measuring real pin geometry & routing visible orthogonal wires + T-junctions ...")
        route_args = json.loads((ag_dir / "03_routing.json").read_text(encoding="utf-8"))
        if out_export_dir:
            route_args["outputDir"] = out_export_dir
        step += 1
        sch_route = run_cli(binary, [
            "invoke", "--session", sid,
            "--code-file", str(js_dir / "03_route_real_geometry.js").replace("\\\\", "/"),
            "--args", json.dumps(route_args, ensure_ascii=False),
            "--timeout", "180000"
        ], ev_dir, step, "route_schematic", timeout=210)
        from drc_eco_engine import audit_stage
        audit_stage(route_args["pinNetMap"], sch_route["value"], ev_dir, "schematic")
        print("Schematic topology checked")

        print("[6/7] Executing V2.5 PCB auto-layout, ultra-fast routing, GND copper pours & 3D preview audit ...")
        pcb_args = json.loads((ag_dir / "04_pcb_plan.json").read_text(encoding="utf-8"))
        pcb_args["newPcbUuid"] = proj_res["value"]["pcbUuid"]
        if out_export_dir:
            pcb_args["outputDir"] = out_export_dir
        step += 1
        pcb_res = run_cli(binary, [
            "invoke", "--session", sid,
            "--code-file", str(js_dir / "04_pcb_layout_route_3d.js").replace("\\\\", "/"),
            "--args", json.dumps(pcb_args, ensure_ascii=False),
            "--timeout", "300000"
        ], ev_dir, step, "pcb_layout_route_3d", timeout=330)
        print("      PCB DRC passed:", pcb_res["value"].get("drcPassed"), "| 3D summary:", pcb_res["value"].get("model3dSummary"))

        print("[7/7] Running V3.0 dual-end netlist check, repair and verification (export disabled by default) ...")
        ver_args = json.loads((ag_dir / "05_verify_export.json").read_text(encoding="utf-8"))
        if out_export_dir:
            ver_args["outputDir"] = out_export_dir
        step += 1
        ver_res = run_cli(binary, [
            "invoke", "--session", sid,
            "--code-file", str(js_dir / "05_verify_heal_export.js").replace("\\\\", "/"),
            "--args", json.dumps(ver_args, ensure_ascii=False),
            "--timeout", "180000"
        ], ev_dir, step, "verify_and_export", timeout=210)
        audit_stage(route_args["pinNetMap"], ver_res["value"], ev_dir, "final")
        print("      ERC errors:", ver_res["value"]["schematicErc"]["errorCount"],
              "| Exported files:", [f["name"] for f in ver_res["value"].get("exportedFiles", [])])
        if (ver_res["value"]["schematicErc"]["errorCount"] or
            ver_res["value"]["pcbDrc"]["passed"] is not True or
            pcb_res["value"].get("ratlineCount") != 0):
            raise SystemExit("Incomplete: ERC/DRC/ratline evidence missing or not clean. See logs.")
        print("Review required: verify netlist, impedance, mechanical and 3D checks. Logs:", ev_dir)
    finally:
        if not args.keep_open:
            subprocess.run([binary, "session", "close", "--session", sid, "--destroy"], capture_output=True)
            print(f"Closed CLI session {{sid}} (--destroy).")
        else:
            print(f"Kept CLI session {{sid}} open for interactive inspection.")


if __name__ == "__main__":
    main()
'''
    driver_path.write_text(code, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="JLCEDA Pro V5.1 One-Sentence Editable Hardware Project Generator")
    parser.add_argument("--prompt", required=True, help="One-sentence natural language hardware description")
    parser.add_argument("--name", default="ESP32S3_Multi_DevBoard", help="Project friendly name")
    parser.add_argument("--out", required=True, help="Output bundle directory")
    parser.add_argument("--width-mm", type=float, help="Optional fixed PCB width in mm (<=100mm recommended)")
    parser.add_argument("--layers", type=int, choices=[2,4,6], default=2)
    parser.add_argument("--power-net")
    parser.add_argument("--height-mm", type=float, help="Optional fixed PCB height in mm (<=100mm recommended)")
    parser.add_argument("--execute-live", action="store_true", help="Immediately run against local lceda-pro if installed")
    args = parser.parse_args()

    manifest = build_hardware_project_bundle(
        prompt=args.prompt,
        friendly_name=args.name,
        output_bundle_dir=args.out,
        board_width_mm=args.width_mm,
        board_height_mm=args.height_mm, layers=args.layers, power_net=args.power_net,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

    if args.execute_live:
        runner_script = Path(args.out).resolve() / "run_on_local_jlceda.py"
        raise SystemExit(
             JlcedaCliRunner(dry_run=False).run(["--help"]).exit_code
             if not runner_script.exists()
             else __import__("subprocess").call([sys.executable, str(runner_script), "--keep-open"])
        )


if __name__ == "__main__":
    main()
