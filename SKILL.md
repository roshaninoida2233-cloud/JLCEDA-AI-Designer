---
name: jlceda-design
description: 嘉立创 EDA 专业版 CLI V5.1。用于生成可编辑工程脚本、规划双层/四层/六层 PCB、分析 epcb2、排查原理图连线、铺铜、DRC、飞线和 3D 模型。
---

# V5.1 多层板工作流

新增检查优先于下文。仅明确写为 NC 的引脚可以标空。器件精确检索失败、引脚表不完整、缺少器件边界或短线冲突时先修复输入。信号在同区尝试直角和有限双折绕行，跨区使用同名标签。不得声称已做全局避障或文字排版检查。生成后核对 step_args/03_routing.json，尤其是未使用的 GPIO 与单引脚网络。运行后查看 evidence_logs/schematic_connectivity.json 和 final_connectivity.json，逐项复核 singlePinNetsToReview。网表核对按连通分组，允许自动改名，不能证明信号用途或实际铜线连通。用 python tests/smoke.py 做离线回归。

以下规则优先于后面的历史说明。先读官方 CLI 指南，核实本机版本、会话、工程和目标板。已有工程先备份，只读检查；新板生成器仅用于新建独立工程，禁止对现有布局重跑。不要自动切换账号或在线模式。

1. 用 python scripts/multilayer.py PCB1.epcb2 只读统计铜层、铺铜、线段、元件和过孔。logical_only 表示物理叠层不完整，禁止据此计算阻抗。
2. 用 python scripts/board_generator.py --prompt "ESP32-S3 USB" --name Demo --out build --layers 4 --power-net +3V3 生成待审脚本。默认两层。核对实际网名、数据手册、器件及封装、引脚、电源能力、结构和射频禁布区。不要直接执行未审核的 --execute-live。
3. 四层按信号/GND/指定电源/信号，六层按信号/GND/信号/指定电源/GND/信号。外层另铺地。六层为实验方案。只将信号层交给自动布线，检查引擎是否遵守层限制、平面连续性、过孔连接和天线净空。分割电源须另行设计。
4. 审核后用 python build/run_on_local_jlceda.py --bin <客户端路径> --keep-open 在新工程运行。04 步需要 01 返回的新 PCB UUID。缺网、碰撞、层序不明确或多板时停止排查。执行失败保留证据，禁止在半成品上直接重跑。
5. USB/MIPI 等必须取得板厂叠层、阻抗表与器件约束，核查线宽、间距、长度差、回流和换层。模板参数不代表受控阻抗，未实现高速自动等长。逐引脚对比网表，复核 ERC、DRC、飞线、丝印、模型绑定及实物接口。缺证据标未验证。默认关闭制造导出，手动导出仅作草稿。任何旧版自动通过或可投产描述均不作为验收依据。



## 历史工作流参考（V1.0 – V4.0）

执行前按需使用 `python3 scripts/guide.py --toc` 与 `python3 scripts/guide.py --section 1-7`（及任务对应章节 `8`、`9-10`、`11-13`）分段读取[官方 AI 操作指南](https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md)，并结合本 Skill 内置的 V1.0–V4.0 引擎脚本执行。

---

## 零、内置自动化引擎工具箱（V1.0 – V4.0）

| 版本演进 | 脚本路径 | 核心能力与适用场景 |
| --- | --- | --- |
| **V1.0 指南与安全运行器** | [`scripts/guide.py`](./scripts/guide.py)<br>[`scripts/cli_runner.py`](./scripts/cli_runner.py) | 官方指南按章节分段读取缓存；本机 `lceda-pro`/`easyeda-pro` 探测、`APP_PROJECT_DIR` 符号链接白名单核验、写前时间戳备份、双层 `ok` 校验与脱敏 JSON 证据留存 |
| **V1.5 原理图排版与可见连线** | [`scripts/sch_layout_router.py`](./scripts/sch_layout_router.py) | 自动选择 A4/A3/A2 图幅、非电气矩形 + `#0055CC` 蓝色中文标题功能分区、≤20 件/批放置、100% 实测 `sch_SourcePin.getGeometry` 正交避障走线、**T 型节点自动拆分为 ≥3 端点线段**、防重叠电源符号与 `setNoConnect` |
| **V2.0 20 大标准电路模块库** | [`scripts/circuit_modules.py`](./scripts/circuit_modules.py) | 内置 20 个经验证的立创商城真实 C 编号模块（Type-C+ESD、AMS1117、MP1584、TP4056、ESP32-S3 / STM32F103 / RP2040 / CH32V203、CH340C 自动下载、SWD、CAN、RS485、电平转换、OLED、WS2812B、按键指示灯、2×10 排针、TF 卡、SHT30、蜂鸣器驱动） |
| **V2.5 PCB 自动布局与 3D 核查** | [`scripts/pcb_layout_3d.py`](./scripts/pcb_layout_3d.py) | 按板框/定位孔 → 射频天线贴边避空 → 板边接口 → 电源环路 → 核心 IC → 去耦卫星贴靠优先级自动摆件；Courtyard 零碰撞松弛求解；极速自动布线（`optimization: 2`）；天线避空双面 GND 铺铜；`getState_Model3D` + `openPcb3DPreview` 真实 3D 灰块核查 |
| **V3.0 自动检查修复与增量改版** | [`scripts/drc_eco_engine.py`](./scripts/drc_eco_engine.py) | Protel2 网表与 PCB 焊盘网络逐脚拓扑/短路/漏连比对；ERC/DRC 安全自愈（铺铜重建、显式 NC 补标，绝不关规则）；增量 ECO 改版（用 `replace`/`update`/`removePinWires` 严格保护 `gge<N>` `Unique ID`）；五级验证报告与 `_REVIEW_DRAFT` 评审草稿门禁 |
| **V4.0 一句话生成完整工程** | [`scripts/board_generator.py`](./scripts/board_generator.py) | 自然语言需求解析 → 模块选型与端口绑定 → 编译生成完整可执行的本地工作流 A 工程包（含 `js_steps/*.js`、`step_args/*.json`、`run_on_local_jlceda.py`、BOM 与引脚电源核查表），本机有客户端时可一键驱动生成 `.eprj3` |

**快速调用示例**：
```bash
# 查看 20 个标准硬件模块目录
python3 scripts/circuit_modules.py --list

# 一句话生成完整可编辑硬件工程执行包（工作流 A）
python3 scripts/board_generator.py \
  --prompt "设计一块双面板 ESP32-S3 开发板，带 Type-C ESD 防护与 3.3V 稳压、I2C OLED 屏幕、WS2812B 彩灯、按键指示灯、MicroSD 卡槽、CAN 总线和双排全 IO 排针" \
  --name "ESP32S3_Multi_DevBoard" \
  --out ./build/esp32s3-devboard
```

---

## 一、核心红线（最高优先级）

1. **本机接口唯一权威**：在线文档可能滞后。执行命令或编写脚本前，必须以本机 `--help`、`doc api`、`doc format` 实时输出为准；发现文档与本机冲突时记录差异，严格按本机签名执行。
2. **授权边界与最小变更**：仅执行用户明确授权的阶段，严格遵守依赖顺序。**只查错、只核对或只导出时，严禁重新建板、重画或覆盖无关板页**；保护用户未保存改动。
3. **写前备份与路径白名单**：修改已有设计前必须先用 `cli_runner.py backup` 保留可恢复副本。仅允许在 `config.json` 的 `APP_PROJECT_DIR`（及 `SYS_FileSystem.getProjectsPaths()`）许可目录内写入，路径必须规范化并解析符号链接以防越界，统一使用正斜杠（`/`）。
4. **严禁估算引脚坐标与猜连**：每次放置、移动、镜像或旋转器件后，必须调用 `sch_SourcePin.getGeometry` 读取真实引脚坐标；连线端点必须精确匹配实测坐标。未知功能引脚严禁猜连。
5. **严禁伪造通过状态**：禁止通过关闭检查项或放宽规则来消除 ERC/DRC 报错；未在 `openPcb3DPreview` 3D 预览亲眼确认模型前，严禁宣称 3D 模型已加载；严禁用旧截图冒充实机结果。
6. **会话与下单安全**：严禁关闭或 `abort` 用户打开的窗口（`origin: "user"`）；未获用户明确授权，严禁自动打开下单页面、提交订单或触发付款。

---

## 二、任务路由（按需裁剪阶段）

| 用户任务类型 | 必走阶段 | 禁止动作 |
| --- | --- | --- |
| **仅检查 / 排错（ERC、DRC、网表、3D 灰块）** | 阶段 1 → `drc_eco_engine.py` / 3D 核查（阶段 2.5 / 3.3 / 5） | 禁止新建/重建工程或改动原有布局走线 |
| **仅导出交付物（网表、BOM、Gerber、坐标、STEP、截图）** | 阶段 1 → 先核查 DRC/一致性 → 导出与文件校验（阶段 2.5 / 3.4） | 禁止改动图页内容；未过检资料须标为**评审草稿** |
| **增量修改 / 改版已有工程（V3.0 ECO）** | 阶段 1（含完整备份）→ `compute_incremental_eco` → `replace`/`update`/`removePinWires` → 全量复检 | 禁止用 `remove + add` 破坏 `Unique ID`（`gge<N>`）与既有 PCB 摆件关联 |
| **一句话/从零交互式设计（V4.0 默认工作流 A）** | 阶段 1 → `board_generator.py`（串联阶段 2 → 阶段 3 → 阶段 5） | 禁止跳过引脚电源核查表、屏障等待与双端网表逐脚比对 |
| **批量/文本化生成 `.eprj3`（仅任务允许时）** | 阶段 1 → 阶段 4（工作流 B：API 建骨架 + 复用库 + `format validate`）→ 编辑器复查 | 禁止在编辑器有未保存改动时并发直接改磁盘文件 |

---

## 三、四大就绪屏障（严禁混用或用固定延时替代）

| 等待 API | 等待目标 | 适用时机与注意事项 |
| --- | --- | --- |
| `eda.dmt_Project.waitForReady()` | 工程树加载/更新完成 | `createProject`、`openProject`、新建图页/板/PCB 后，读取 `getCurrentProjectInfo()` 前 |
| `eda.dmt_EditorControl.waitForDocumentReady(tabId)` | 指定文档标签页打开就绪 | `openDocument(uuid)` 或 `openPcb3DPreview` 后，调用文档层 API、截图或启动自动布线前 |
| `eda.sch_SourceDocument.waitForPersistReady({ projectId, docIds?, timeoutMs? })` | `.eprj3` 目录工程 Source 数据落盘 | Source 写入后、从磁盘读文件或关工程前。`PERSIST_TIMEOUT` 可提至 `120000` 重试；云工程 `{ notApplicable: true }` 视为成功 |
| `eda.sch_Document.waitForAllDocsConsistent()` | 原理图画布与拓扑重建完成 | 原理图 `save()` 或 Source 写入后，执行 `sch_Drc.check`、导出网表或截图前。**仅原理图激活时有效**；PCB 激活时立即返回 `{ ok: false, timeout: false }`（代表不可用而非超时） |

---

## 四、标准执行流程

### 阶段 1：前置确认、环境核验与命令契约（指南第 1–7 节）

1. **确认用户决策项**：确认工程目录、目标板/图页、交付物、新建或修改、工程名称等。缺关键值时一次性集中询问，不编造。提前说明长耗时操作、仅 GUI 操作（如导入 `.eext`）及在线版不支持 CLI 桥接的限制。
2. **定位进程与 Shell 捕获**：国内版 `lceda-pro`、海外版 `easyeda-pro`；未安装时提示用户手动安装，绝不自行下载。Windows PowerShell 直接重定向无法捕获 stdout，优先用 `bash` / Git Bash 或 Python `subprocess.run(..., capture_output=True)`。执行 `--help`、`doctor`、`mode query`、`session list`。
3. **运行模式与白名单备份**：`mode switch` 仅支持 `offline` <-> `half_offline`（半离线不可称为在线），切换前必须说明全局影响。核对 `config.json` 中 `APP_PROJECT_DIR` 并解析符号链接。修改前必须先备份。
4. **渐进查文档与 `invoke` 契约**：按 `doc api --search` → `--class-name` → `--method-name` 核实签名。脚本一律用 `invoke --code-file` + `--args` JSON 对象执行；同时检查外层 `ok` 与内部业务结果（含 `format validate` 的 `value.ok`）；关键返回值脱敏落盘存 JSON；超时后后台仍运行，必须先回读幂等判重再决定是否重试。

### 阶段 2：原理图分区排版与可见正交连线（指南第 8.1–8.11 节，V1.5 / V2.0）

1. **工程绑定与精确选型（8.1–8.3）**：树变更等 `waitForReady()`，开页等 `waitForDocumentReady(tabId)`，Source API 传真实 `{ projectId, schematicName, pageName }`（名称而非 UUID）。选型优先调 `getByLcscIds` / `searchByProperties` / `batchSearchDevices` 精确核实立创 C 编号、符号、封装与手册，建立引脚与电源核查表（核对复用、Boot/Strapping 脚、电压域、极性、FPC 接触面）。
2. **分批放件与实测几何（8.4）**：按 **20–25 个/批** 调用 `sch_SourcePrimitiveComponent.add`（`x, y` 为锚点），`properties` 严禁含 `Symbol` / `Device` / `Footprint` 等结构保留键。每次放置/变换后必须立即调 `sch_SourcePin.getGeometry` 获取真实引脚坐标、`side` 与 `bodyBBox`。
3. **蓝色标题功能分区与 T 型拆段连线（8.5）**：用非电气矩形框（`sch_SourcePrimitiveRectangle.add`）划分功能区，打开图页后用 `sch_PrimitiveText.create(..., '#0055CC', ..., true)` 绘制**蓝色加粗中文标题**。区内用正交折线（`sch_SourcePrimitiveWire.add`）可见连接，跨区用 `addNetLabel`，电源/地符号防重叠朝外摆放。**注意**：Source 导线不自动吸附或打断，**T 型分支必须将原线段在交点处拆为两段（保证交点汇聚 ≥3 个线段端点以渲染连接圆点并消除 `SHOWDANDLING`）**；未用脚显式 `setNoConnect`。
4. **回读、ERC 与网表逐脚比对（8.6–8.11）**：每批 Source 回读，等 `waitForPersistReady` 与 `waitForAllDocsConsistent`；运行 `sch_Drc.check(true, false, true)`（注意 `strict=true` 时 warning 也会使布尔模式返回 `false`，须按 `type` 区分 `error`/`warn` 并复核全部浮空脚）；导出 Protel2 网表、BOM、预览图并按设计意图逐脚比对。

### 阶段 3：PCB 自动布局避让、布线铺铜与制板交付（指南第 8.12–8.15 节，V2.5 / V3.0）

1. **受控同步与原子事务（8.12）**：打开 PCB 等 `waitForDocumentReady`，涉及删除或覆盖布局的 `importChanges` 先在副本复验。批量修改包裹在 `beginCommandGroup` / `commitCommandGroup` / `rollbackCommandGroup` 内。
2. **优先级摆件与物理避让**：严格按 **板框（`layerId = 11`）及定位孔/禁布区 → 板边接口与射频天线（天线贴边且下方双面禁铺铜）→ 电源主回路 → 核心主控 → 晶振/传感器（远离热源）→ 去耦电容（卫星式紧贴对应电源脚）** 布局，经 Courtyard 碰撞求解确保 0 重叠，再读 `getAllPinsByPrimitiveId` 复核焊盘间距。
3. **异步极速布线、避空铺铜与 DRC**：调用 `startAutoRouting({ optimization: 2, engineConfig })` 并用 `sys_Timer.setTimeoutTimer` 轮询 `getAutoJobStatus(jobId)` 直至 `completed`；用带天线避空缺口的多边形创建双面 GND 覆铜并调 `pcb_PrimitivePour.rebuildAllCopperRegions()`；核查飞线、`pcb_Drc.check` / `checkDetailed` 及双端网表一致性。严禁关检查或放宽规则消错；保存后在独立副本重开复检。
4. **防静默失败导出与下单红线（8.13–8.15）**：`saveFileToFileSystem` 遇同名文件不覆盖且直接返回 `false`，写前必须先 `deleteFileInFileSystem` 并校验返回布尔值。未 100% 过检的 Gerber/BOM/坐标文件必须标为 `_REVIEW_DRAFT`（**评审草稿**）。严禁调 `place*Order`；仅用户要求时返回 `get*OrderUrl()`，未获明确授权不打开链接、不下单、不付款。

### 阶段 4：直接生成工程文件（指南第 9–10 节，工作流 B — 仅在允许时使用）

仅在允许直接写文件的批量/Git 任务中使用（用户指定仅用 CLI 时必须走工作流 A）：API 建骨架并提取真实库段落与 PCB 模板记录 → `doc format` 逐字段核对 → `{外壳}||{负载}|` + 纯 `LF` 换行 → `format validate --file` 校验 `value.ok === true` → 编辑器重载复查图元数、DRC 与截图。

---

## 五、3D 预览、录屏、排错与五级交付报告（指南第 11–13 节）

1. **3D 模型与位置分治核查**：先调 `comp.getState_Model3D()` 与 `lib_3DModel.get(uuid, libraryUuid)` 排查未绑定或离线不可达导致的灰块，再调 `dmt_EditorControl.openPcb3DPreview(pcbTabId)` 等待网格渲染后截取正反面与关键接插件视图；**未在真实 3D 预览看到模型前，严禁宣称模型已加载**。
2. **录屏规范**：仅录指定编辑器窗口，完整保留真实摆件、布线、最后一次 DRC 零报错与整板预览；标明倍速与静帧，严禁用旧截图冒充。
3. **五级交付报告与会话清理**：保留 `.eprj3` 完整可编辑目录，清晰报告 **① 格式验证 / ② 原理图 ERC / ③ PCB DRC / ④ 双端网表一致性 / ⑤ 实板打样验证（未打样须注明）** 状态、未决项与未验证范围。仅对自己创建的临时 CLI 会话执行 `session close --session <id> --destroy`，绝不关闭用户窗口。
