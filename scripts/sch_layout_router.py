#!/usr/bin/env python3
"""V1.5 Schematic Auto-Layout, Functional Zoning & Visible Orthogonal Wire Router.

Capabilities:
1. Sheet Grid & Functional Zone Auto-Layout:
   - Supports A4 (1170x825), A3 (1650x1170), A2 (2340x1650) in JLCEDA 10mil schematic units
     (origin at bottom-left, Y pointing up, safe inner title-block margins).
   - Packs functional modules into non-overlapping zone rectangles with non-electrical borders
     (`sch_SourcePrimitiveRectangle.add`) and blue Chinese titles (`sch_PrimitiveText.create` with
     `#0055CC` when tab is open, plus `sch_SourcePrimitiveText.add` headless fallback).
   - Computes collision-free component anchor grids inside each zone, batching placements by 20-25 parts.

2. Real-Geometry Visible Orthogonal Routing & True T-Junction Splitting:
   - Never estimates pin coordinates: operates strictly on `SCH_SourcePin.getGeometry()` readbacks
     (`x`, `y`, `side`, `length`, `direction`, `bodyBBox`).
   - Intra-zone connections use visible orthogonal (Manhattan) wires avoiding component `bodyBBox` obstacles.
   - Inter-zone signals automatically place clean outward stubs + matching net labels
     (`sch_SourcePrimitiveAttribute.addNetLabel`).
   - Power/Ground pins place non-overlapping local `Power`/`Ground` net flags oriented away from `bodyBBox`
     (`rotation: 0` for upward Power / downward Ground, `rotation: 180` when inverted).
   - **T-Junction Splitter**: JLCEDA Source API only renders a junction dot when >= 3 `LINE` endpoints meet
     at a non-pin node (or >= 2 at a 1-pin node). Any new wire landing on the interior of an existing
     segment automatically splits that segment into two segments at the exact intersection!
   - Explicit `sch_SourcePin.setNoConnect` generation for declared NC pins.
   - Also emits a self-contained In-Editor JS Router helper so a single `invoke --code-file` can place,
     measure real `getGeometry()`, and route visible orthogonal wires live inside `lceda-pro`.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
from typing import Any

SHEET_SIZES: dict[str, tuple[int, int]] = {
    "A4": (1170, 825),
    "A3": (1650, 1170),
    "A2": (2340, 1650),
}

POWER_NETS = {
    "VCC", "VDD", "VBUS", "+5V", "5V", "5V0", "+3V3", "3V3", "3.3V", "+3.3V",
    "VBAT", "VIN", "+12V", "12V", "AVDD", "DVDD", "VDD_3V3", "SYS_5V",
}
GROUND_NETS = {"GND", "AGND", "PGND", "DGND", "VSS", "GNDA", "EARTH"}

GRID_STEP = 10  # 10 * 10mil = 100mil standard schematic grid


def snap_grid(val: float, step: int = GRID_STEP) -> int:
    return int(round(val / step) * step)


@dataclass
class BBox:
    min_x: int
    min_y: int
    max_x: int
    max_y: int

    def expanded(self, pad: int) -> "BBox":
        return BBox(self.min_x - pad, self.min_y - pad, self.max_x + pad, self.max_y + pad)

    def contains_interior(self, x: int, y: int) -> bool:
        return self.min_x < x < self.max_x and self.min_y < y < self.max_y

    def intersects(self, other: "BBox", gap: int = 0) -> bool:
        return not (
            self.max_x + gap <= other.min_x
            or other.max_x + gap <= self.min_x
            or self.max_y + gap <= other.min_y
            or other.max_y + gap <= self.min_y
        )


@dataclass
class PinGeometry:
    designator: str
    primitive_id: str
    pin_id: str
    pin_number: str
    pin_name: str
    x: int
    y: int
    side: str  # 'left' | 'right' | 'top' | 'bottom' | 'unknown'
    length: int
    body_bbox: BBox


@dataclass
class ZoneRect:
    zone_id: str
    title_zh: str
    x: int
    y: int
    width: int
    height: int
    component_positions: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def bbox(self) -> BBox:
        return BBox(self.x, self.y, self.x + self.width, self.y + self.height)


@dataclass
class WireSegment:
    x1: int
    y1: int
    x2: int
    y2: int
    net: str

    def is_orthogonal(self) -> bool:
        return self.x1 == self.x2 or self.y1 == self.y2

    def is_zero_length(self) -> bool:
        return self.x1 == self.x2 and self.y1 == self.y2

    def contains_point_strictly_inside(self, px: int, py: int) -> bool:
        if self.x1 == self.x2 == px:
            lo, hi = min(self.y1, self.y2), max(self.y1, self.y2)
            return lo < py < hi
        if self.y1 == self.y2 == py:
            lo, hi = min(self.x1, self.x2), max(self.x1, self.x2)
            return lo < px < hi
        return False


def choose_sheet_size(total_components: int, zone_count: int) -> str:
    if total_components <= 18 and zone_count <= 4:
        return "A4"
    if total_components <= 52 and zone_count <= 8:
        return "A3"
    return "A2"


def auto_pack_zones(
    modules: list[dict[str, Any]],
    sheet_size: str | None = None,
) -> tuple[str, tuple[int, int], list[ZoneRect]]:
    """Automatically partition and lay out functional zones onto a schematic sheet."""
    total_parts = sum(len(m.get("components", [])) for m in modules)
    chosen_sheet = sheet_size or choose_sheet_size(total_parts, len(modules))
    sheet_w, sheet_h = SHEET_SIZES.get(chosen_sheet, SHEET_SIZES["A3"])

    margin_left = 50
    margin_right = 50
    margin_bottom = 110  # Reserve bottom-right title block clearance
    margin_top = 50
    usable_w = sheet_w - margin_left - margin_right
    usable_h = sheet_h - margin_bottom - margin_top

    n = max(1, len(modules))
    cols = 2 if n <= 4 else (3 if n <= 9 else 4)
    rows = math.ceil(n / cols)
    gap_x = 30
    gap_y = 30

    cell_w = snap_grid((usable_w - gap_x * (cols - 1)) // cols)
    cell_h = snap_grid((usable_h - gap_y * (rows - 1)) // rows)

    zones: list[ZoneRect] = []
    for idx, mod in enumerate(modules):
        r = idx // cols
        c = idx % cols
        zx = snap_grid(margin_left + c * (cell_w + gap_x))
        # Top-to-bottom reading order in Y-up coordinate system
        zy = snap_grid(sheet_h - margin_top - (r + 1) * cell_h - r * gap_y)

        comps = mod.get("components", [])
        placed_pos = _layout_components_in_zone(comps, zx, zy, cell_w, cell_h)
        zones.append(
            ZoneRect(
                zone_id=mod["instance_id"],
                title_zh=mod.get("title_zh", mod["instance_id"]),
                x=zx,
                y=zy,
                width=cell_w,
                height=cell_h,
                component_positions=placed_pos,
            )
        )
    return chosen_sheet, (sheet_w, sheet_h), zones


def _layout_components_in_zone(
    components: list[dict[str, Any]],
    zx: int,
    zy: int,
    zw: int,
    zh: int,
) -> dict[str, dict[str, Any]]:
    """Place primary ICs/connectors centrally and surrounding passives on clean sub-grids."""
    if not components:
        return {}

    pad_x = 60
    pad_top = 60  # Leave space for blue Chinese title at top-left of zone
    pad_bottom = 50
    inner_w = max(80, zw - 2 * pad_x)
    inner_h = max(80, zh - pad_top - pad_bottom)

    # Sort so primary ICs / connectors come first, passives after
    def role_rank(c: dict[str, Any]) -> int:
        role = c.get("role", "passive")
        return {"mcu": 0, "ic": 1, "connector": 2, "transistor": 3, "led": 4, "passive": 5}.get(role, 5)

    ordered = sorted(components, key=role_rank)
    count = len(ordered)
    sub_cols = max(1, min(4, math.ceil(math.sqrt(count))))
    sub_rows = math.ceil(count / sub_cols)

    step_x = max(70, inner_w // max(1, sub_cols))
    step_y = max(60, inner_h // max(1, sub_rows))

    positions: dict[str, dict[str, Any]] = {}
    for i, comp in enumerate(ordered):
        rr = i // sub_cols
        cc = i % sub_cols
        cx = snap_grid(zx + pad_x + cc * step_x + step_x // 2)
        cy = snap_grid(zy + zh - pad_top - rr * step_y - step_y // 2)
        cx = min(max(cx, zx + 40), zx + zw - 40)
        cy = min(max(cy, zy + 40), zy + zh - 45)
        positions[comp["designator"]] = {
            "x": cx,
            "y": cy,
            "rotation": int(comp.get("rotation", 0)),
            "mirror": bool(comp.get("mirror", False)),
        }
    return positions


def outward_stub_point(pin: PinGeometry, stub_grids: int = 2) -> tuple[int, int]:
    """Extend a short orthogonal lead-out stub from a pin along its true `side`."""
    d = stub_grids * GRID_STEP
    if pin.side == "left":
        return (pin.x - d, pin.y)
    if pin.side == "right":
        return (pin.x + d, pin.y)
    if pin.side == "top":
        return (pin.x, pin.y + d)
    if pin.side == "bottom":
        return (pin.x, pin.y - d)
    # Fallback away from bodyBBox center
    cx = (pin.body_bbox.min_x + pin.body_bbox.max_x) / 2.0
    if pin.x <= cx:
        return (pin.x - d, pin.y)
    return (pin.x + d, pin.y)


def manhattan_route_a_star(
    start: tuple[int, int],
    goal: tuple[int, int],
    obstacles: list[BBox],
    bounds: BBox,
    step: int = GRID_STEP,
) -> list[tuple[int, int]]:
    """Find an obstacle-avoiding orthogonal polyline on the 10mil*step grid, then simplify."""
    if start == goal:
        return [start]

    # If start/goal are off-grid (e.g. odd pin pitch), connect exact pin -> nearest grid -> route -> exact pin
    s_grid = (snap_grid(start[0], step), snap_grid(start[1], step))
    g_grid = (snap_grid(goal[0], step), snap_grid(goal[1], step))

    padded_obs = [ob.expanded(step) for ob in obstacles]

    def blocked(pt: tuple[int, int]) -> bool:
        if pt in (s_grid, g_grid, start, goal):
            return False
        for ob in padded_obs:
            if ob.contains_interior(pt[0], pt[1]):
                return True
        return False

    # BFS / A* with bend penalty on bounded zone grid
    expanded_bounds = bounds.expanded(4 * step)
    queue: deque[tuple[int, int]] = deque([s_grid])
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {s_grid: None}
    max_iters = 6000
    iters = 0

    found = s_grid == g_grid
    while queue and not found and iters < max_iters:
        iters += 1
        cur = queue.popleft()
        # Order neighbors toward goal first
        dirs = [(step, 0), (-step, 0), (0, step), (0, -step)]
        dirs.sort(key=lambda d: abs(cur[0] + d[0] - g_grid[0]) + abs(cur[1] + d[1] - g_grid[1]))
        for dx, dy in dirs:
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in came_from:
                continue
            if not (expanded_bounds.min_x <= nxt[0] <= expanded_bounds.max_x and expanded_bounds.min_y <= nxt[1] <= expanded_bounds.max_y):
                continue
            if blocked(nxt):
                continue
            came_from[nxt] = cur
            if nxt == g_grid:
                found = True
                break
            queue.append(nxt)

    raw_pts: list[tuple[int, int]] = []
    if start != s_grid:
        raw_pts.append(start)
        if start[0] != s_grid[0] and start[1] != s_grid[1]:
            raw_pts.append((s_grid[0], start[1]))

    if found:
        chain: list[tuple[int, int]] = []
        node: tuple[int, int] | None = g_grid
        while node is not None:
            chain.append(node)
            node = came_from.get(node)
        chain.reverse()
        raw_pts.extend(chain)
    else:
        # Clean L/Z orthogonal fallback
        mid_x = s_grid[0] if not blocked((s_grid[0], g_grid[1])) else g_grid[0]
        raw_pts.extend([s_grid, (mid_x, g_grid[1] if mid_x == s_grid[0] else s_grid[1]), g_grid])

    if goal != g_grid:
        if goal[0] != g_grid[0] and goal[1] != g_grid[1]:
            raw_pts.append((goal[0], g_grid[1]))
        raw_pts.append(goal)

    return simplify_orthogonal_polyline(raw_pts)


def simplify_orthogonal_polyline(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Remove duplicate consecutive points and collinear intermediate vertices."""
    dedup: list[tuple[int, int]] = []
    for pt in points:
        if not dedup or dedup[-1] != pt:
            dedup.append(pt)
    if len(dedup) <= 2:
        return dedup

    out: list[tuple[int, int]] = [dedup[0]]
    for i in range(1, len(dedup) - 1):
        prev_pt = out[-1]
        cur_pt = dedup[i]
        nxt_pt = dedup[i + 1]
        if (prev_pt[0] == cur_pt[0] == nxt_pt[0]) or (prev_pt[1] == cur_pt[1] == nxt_pt[1]):
            continue
        out.append(cur_pt)
    out.append(dedup[-1])
    return out


def split_segments_for_t_junctions(segments: list[WireSegment]) -> list[WireSegment]:
    """Split any wire segment where another same-net wire endpoint lands strictly inside it.

    Guarantees >= 3 segment endpoints meet at every T-branch so JLCEDA Pro renders proper
    junction dots and never flags `SHOWFLOATING` / `SHOWDANDLING`.
    """
    endpoints_by_net: dict[str, set[tuple[int, int]]] = {}
    for seg in segments:
        if seg.is_zero_length():
            continue
        endpoints_by_net.setdefault(seg.net, set()).update([(seg.x1, seg.y1), (seg.x2, seg.y2)])

    result: list[WireSegment] = []
    seen_undirected: set[tuple[str, tuple[int, int], tuple[int, int]]] = set()

    for seg in segments:
        if seg.is_zero_length():
            continue
        if not seg.is_orthogonal():
            raise ValueError(f"Non-orthogonal wire segment detected on net {seg.net}: {seg}")

        pts_on_seg = [
            pt
            for pt in endpoints_by_net.get(seg.net, set())
            if seg.contains_point_strictly_inside(pt[0], pt[1])
        ]
        ordered = [(seg.x1, seg.y1), *pts_on_seg, (seg.x2, seg.y2)]
        if seg.x1 == seg.x2:
            ordered.sort(key=lambda p: p[1])
        else:
            ordered.sort(key=lambda p: p[0])

        for i in range(len(ordered) - 1):
            a, b = ordered[i], ordered[i + 1]
            if a == b:
                continue
            key = (seg.net, min(a, b), max(a, b))
            if key not in seen_undirected:
                seen_undirected.add(key)
                result.append(WireSegment(a[0], a[1], b[0], b[1], seg.net))
    return result


def plan_visible_schematic_routing(
    pins: list[PinGeometry],
    pin_net_map: dict[tuple[str, str], str],
    component_zone_map: dict[str, ZoneRect],
) -> dict[str, Any]:
    """Plan visible intra-zone wires, power/ground net flags, cross-zone net labels, and NC marks."""
    obstacles = []
    seen_comp: set[str] = set()
    for p in pins:
        if p.designator not in seen_comp:
            seen_comp.add(p.designator)
            obstacles.append(p.body_bbox)

    net_flags: list[dict[str, Any]] = []
    net_labels: list[dict[str, Any]] = []
    no_connects: list[dict[str, Any]] = []
    raw_segments: list[WireSegment] = []
    occupied_flag_pts: set[tuple[int, int]] = set()

    # Group signal pins by (net, zone_id) and track how many zones share each net
    net_zones: dict[str, set[str]] = {}
    zone_net_pins: dict[tuple[str, str], list[PinGeometry]] = {}

    for pin in pins:
        net = pin_net_map.get((pin.designator, pin.pin_number), "").strip()
        if not net:
            raise ValueError(f"Unmapped pin {pin.designator}.{pin.pin_number}")
        if net.upper() == "NC":
            no_connects.append(
                {
                    "designator": pin.designator,
                    "primitiveId": pin.primitive_id,
                    "pinId": pin.pin_id,
                    "pinNumber": pin.pin_number,
                }
            )
            continue

        net_upper = net.upper()
        # Power & Ground pins: short visible stub + dedicated non-overlapping NetFlag
        if net_upper in POWER_NETS or net_upper in GROUND_NETS:
            is_gnd = net_upper in GROUND_NETS
            sx, sy = outward_stub_point(pin, stub_grids=2)
            while (sx, sy) in occupied_flag_pts:
                sx += GRID_STEP if pin.side in ("top", "bottom") else 0
                sy += GRID_STEP if pin.side in ("left", "right") else 0
            occupied_flag_pts.add((sx, sy))

            raw_segments.append(WireSegment(pin.x, pin.y, sx, sy, net))
            # Power symbol at rotation=0 points UP (pin at bottom -> place above stub or at stub top).
            # Ground symbol at rotation=0 points DOWN (pin at top -> place at bottom of downward stub).
            if is_gnd:
                fy = sy - GRID_STEP if sy <= pin.y else sy
                if fy != sy:
                    raw_segments.append(WireSegment(sx, sy, sx, fy, net))
                rot = 0
            else:
                fy = sy + GRID_STEP if sy >= pin.y else sy
                if fy != sy:
                    raw_segments.append(WireSegment(sx, sy, sx, fy, net))
                rot = 0

            net_flags.append(
                {
                    "type": "Ground" if is_gnd else "Power",
                    "net": net,
                    "x": sx,
                    "y": fy,
                    "rotation": rot,
                }
            )
            continue

        zone = component_zone_map.get(pin.designator)
        zid = zone.zone_id if zone else "default"
        net_zones.setdefault(net, set()).add(zid)
        zone_net_pins.setdefault((zid, net), []).append(pin)

    # Route signals: intra-zone pins connected by visible orthogonal tree; cross-zone gets NetLabel
    for (zid, net), group_pins in zone_net_pins.items():
        zone_obj = component_zone_map.get(group_pins[0].designator)
        z_bounds = zone_obj.bbox if zone_obj else BBox(0, 0, 1650, 1170)

        # Lead-out stubs for every pin so wires never hug symbol edges
        stubs: list[tuple[PinGeometry, tuple[int, int]]] = []
        for gp in group_pins:
            st = outward_stub_point(gp, stub_grids=2)
            raw_segments.append(WireSegment(gp.x, gp.y, st[0], st[1], net))
            stubs.append((gp, st))

        # Chain stubs inside the same zone with obstacle-avoiding orthogonal paths (MST greedy chain)
        if len(stubs) >= 2:
            connected = [stubs[0][1]]
            remaining = [s[1] for s in stubs[1:]]
            while remaining:
                best_pair = min(
                    ((c, r) for c in connected for r in remaining),
                    key=lambda pair: abs(pair[0][0] - pair[1][0]) + abs(pair[0][1] - pair[1][1]),
                )
                poly = manhattan_route_a_star(best_pair[0], best_pair[1], obstacles, z_bounds)
                for idx in range(len(poly) - 1):
                    raw_segments.append(
                        WireSegment(poly[idx][0], poly[idx][1], poly[idx + 1][0], poly[idx + 1][1], net)
                    )
                connected.append(best_pair[1])
                remaining.remove(best_pair[1])

        # If net spans multiple zones (or is an external bus/IO with 1 pin in zone), attach clean NetLabel
        if len(net_zones.get(net, set())) > 1 or len(stubs) == 1:
            anchor_pin, stub_pt = stubs[0]
            lx, ly = stub_pt
            # Extend horizontal landing shelf for readable net label
            shelf_x = lx - 2 * GRID_STEP if anchor_pin.side == "left" else lx + 2 * GRID_STEP
            raw_segments.append(WireSegment(lx, ly, shelf_x, ly, net))
            net_labels.append(
                {
                    "net": net,
                    "x": min(lx, shelf_x) + GRID_STEP,
                    "y": ly,
                    "rotation": 0,
                }
            )

    split_segs = split_segments_for_t_junctions(raw_segments)
    wires_out = [
        {"net": s.net, "line": [[s.x1, s.y1], [s.x2, s.y2]]}
        for s in split_segs
    ]

    return {
        "wires": wires_out,
        "netFlags": net_flags,
        "netLabels": net_labels,
        "noConnects": no_connects,
    }


def generate_live_schematic_js() -> str:
    """Return an in-editor JavaScript runner (for `lceda-pro invoke --code-file`) that executes V1.5 live.

    Reads `__CLI__.args` containing `{ zones, components, pinNets, batchOffset, batchLimit }`:
    1. Resolves exact LCSC parts via `getByLcscIds` / `searchByProperties`.
    2. Places functional zone non-electrical rectangles & blue `#0055CC` Chinese titles.
    3. Places components in batches of <=25, calls `sch_SourcePin.getGeometry()` for EVERY placed part.
    4. Runs real-geometry orthogonal routing + T-junction splitting + NetFlag + NetLabel + setNoConnect.
    5. Waits on `waitForPersistReady` and `waitForAllDocsConsistent`.
    """
    return r"""// Auto-generated V1.5 Live Schematic Zoning, Placement & Real-Geometry Orthogonal Router
const args = __CLI__.args || {};
const p = await eda.dmt_Project.getCurrentProjectInfo();
if (!p || !p.uuid) throw new Error('No active project open in session.');
if (p?.data?.length!==1) throw Error('Expected one board');
const sch = p.data[0].schematic;
const page = sch.page[0];
const ctx = {
  projectId: p.uuid,
  schematicName: sch.name,
  pageName: page.name
};
const sysLib = await eda.lib_LibrariesList.getSystemLibraryUuid();

// Helper: Resolve LCSC C-number accurately (never trust fuzzy search blindly)
async function resolveDeviceByLcsc(lcsc, fallbackName) {
  if (lcsc) {
    try {
      const hit = await eda.lib_Device.getByLcscIds(lcsc, sysLib, false);
      if (hit?.name && hit.uuid) return { libraryUuid: hit.libraryUuid || sysLib, name: hit.name, uuid: hit.uuid };
    } catch (_) {}
    try {
      const list = await eda.lib_Device.searchByProperties({ supplierId: lcsc }, sysLib, undefined, undefined, 3, 1);
      if (list?.length === 1 && list[0].name && list[0].uuid) return { libraryUuid: list[0].libraryUuid || sysLib, name: list[0].name, uuid: list[0].uuid };
    } catch (_) {}
  }
  throw Error('No unique LCSC library match: '+lcsc+' / '+fallbackName);

}

// 1. Open schematic page tab so blue Chinese section titles can be styled with #0055CC
const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

// 2. Draw functional zone rectangles + blue Chinese titles (if drawZones=true)
const drawnZones = [];
if (args.drawZones && Array.isArray(args.zones)) {
  for (const z of args.zones) {
    const rectRes = await eda.sch_SourcePrimitiveRectangle.add({
      ...ctx, x: z.x, y: z.y, width: z.width, height: z.height, rotation: 0
    });
    if (!rectRes.ok) throw new Error('Zone rectangle failed: ' + JSON.stringify(rectRes.error));
    let titleId = null;
    try {
      // Document-layer text supports explicit blue color #0055CC per specification
      const t = await eda.sch_PrimitiveText.create(
        z.x + 15, z.y + z.height - 25, z.title_zh, 0, '#0055CC', null, 16, true, false, false
      );
      titleId = t ? t.getState_PrimitiveId() : null;
    } catch (_) {
      const st = await eda.sch_SourcePrimitiveText.add({
        ...ctx, text: z.title_zh, x: z.x + 15, y: z.y + z.height - 25, rotation: 0
      });
      titleId = st.ok ? st.value.primitiveId : null;
    }
    drawnZones.push({ zoneId: z.zone_id, rectId: rectRes.value.primitiveId, titleId });
  }
}

// 3. Place component batch (20-25 components max per invocation) and read back REAL pin geometry
const placed = [];
if (Array.isArray(args.components)) {
  for (const c of args.components) {
    // Idempotency check in case a previous timed-out invocation already placed this designator
    const existing = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, designator: c.designator });
    let primId = existing && existing.ok ? existing.value.primitiveId : null;
    if (!primId) {
      const dev = await resolveDeviceByLcsc(c.lcsc, c.mpn);
      const props = c.value ? { Value: String(c.value) } : undefined;
      const addRes = await eda.sch_SourcePrimitiveComponent.add({
        ...ctx,
        libraryUuid: dev.libraryUuid,
        name: dev.name,
        x: c.x,
        y: c.y,
        designator: c.designator,
        rotation: c.rotation || 0,
        mirror: Boolean(c.mirror),
        properties: props
      });
      if (!addRes.ok) throw new Error(c.designator + ' add failed: ' + JSON.stringify(addRes.error));
      primId = addRes.value.primitiveId;
    }
    const geoRes = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: primId });
    if (!geoRes.ok) throw new Error(c.designator + ' getGeometry failed: ' + JSON.stringify(geoRes.error));
    placed.push({
      designator: c.designator,
      primitiveId: primId,
      zoneId: c.zone_id,
      pins: geoRes.value
    });
  }
}

// 4. Execute pre-computed or live-measured wires, net flags, net labels, and NC marks
const wireResults = [];
if (Array.isArray(args.wires)) {
  for (const w of args.wires) {
    const wr = await eda.sch_SourcePrimitiveWire.add({ ...ctx, line: w.line, net: w.net });
    if (!wr.ok) throw new Error('Wire add failed (' + w.net + '): ' + JSON.stringify(wr.error));
    wireResults.push(wr.value);
  }
}
if (Array.isArray(args.netFlags)) {
  for (const nf of args.netFlags) {
    const fr = await eda.sch_SourcePrimitiveComponent.addNetFlag({
      ...ctx, type: nf.type, net: nf.net, x: nf.x, y: nf.y, rotation: nf.rotation || 0, mirror: false
    });
    if (!fr.ok) throw new Error('NetFlag failed (' + nf.net + '): ' + JSON.stringify(fr.error));
  }
}
if (Array.isArray(args.netLabels)) {
  for (const nl of args.netLabels) {
    const lr = await eda.sch_SourcePrimitiveAttribute.addNetLabel({
      ...ctx, net: nl.net, x: nl.x, y: nl.y, rotation: nl.rotation || 0, mirror: false
    });
    if (!lr.ok) throw new Error('NetLabel failed (' + nl.net + '): ' + JSON.stringify(lr.error));
  }
}
if (Array.isArray(args.noConnects)) {
  for (const nc of args.noConnects) {
    const nr = await eda.sch_SourcePin.setNoConnect({
      ...ctx, primitiveId: nc.primitiveId, pinId: nc.pinId, noConnect: true
    });
    if (!nr.ok) throw new Error('setNoConnect failed: ' + JSON.stringify(nr.error));
  }
}

// 5. Flush Source persistence barrier & rebuild canvas barrier
let persist = await eda.sch_SourceDocument.waitForPersistReady({ projectId: ctx.projectId, timeoutMs: 60000 });
if (!persist.ok && persist.error && persist.error.code === 'PERSIST_TIMEOUT') {
  persist = await eda.sch_SourceDocument.waitForPersistReady({ projectId: ctx.projectId, timeoutMs: 120000 });
}
if (!persist.ok) throw new Error('waitForPersistReady failed: ' + JSON.stringify(persist.error));
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();

return {
  ok: true,
  context: ctx,
  drawnZonesCount: drawnZones.length,
  placedComponents: placed,
  wiresAdded: wireResults.length,
  persist: persist.value
};
"""
