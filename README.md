# JLCEDA AI Designer

面向嘉立创 EDA 专业版的 Codex Skill。根据中文需求选择电路模板，生成供审核的原理图与 PCB 自动化脚本，通过桌面 CLI 在新工程中执行。

**V5.1 是实验版本。** 已通过离线模拟测试，尚未完成客户端整板验证。不能将生成结果直接用于生产。

## 快速试用

需要 Python 3.10+。离线测试还需 Node.js 18+。在仓库根目录运行以下命令。

~~~sh
python tests/smoke.py
python scripts/board_generator.py --prompt "ESP32-S3-WROOM-1-N16R8 USB" --name S3Demo --out build --layers 4 --power-net +3V3
~~~

检查 build/step_args 中的选料、引脚映射和板层设置。默认双层，四层和六层需要指定实际存在的电源网名。六层方案仍在试验中。

## 安装与执行

将本仓库内容放在 ~/.codex/skills/jlceda-design/ 下，确保 SKILL.md 直接位于该目录。若已有同名技能，先备份旧版。新开 Codex 会话后调用 $jlceda-design。

客户端执行前先阅读[官方 CLI 指南](https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md)，确认安装支持 CLI 的专业版。审核生成脚本后，在新建的独立工程中试运行。

~~~sh
python build/run_on_local_jlceda.py --bin "C:/Program Files/lceda-pro/lceda-pro.exe" --keep-open
~~~

请按实际安装路径调整。检查 build/evidence_logs 中的 schematic_connectivity.json 和 final_connectivity.json。单引脚网络、封装、阻抗、天线净空和 3D 模型仍需人工核对。检查失败时先查看日志，避免在半成品上重跑。

## 设计与验证

- 原理图按功能分区。同区尝试正交连线，跨区用同名标签。缺失引脚映射时停止。
- PCB 支持两层、四层、六层规划，检查摆件回读、布线结果和 DRC。未实现高速差分自动等长。
- 使用 python scripts/multilayer.py PCB1.epcb2 只读分析参考板。参考源与测试范围见 [测试说明](tests/README.md)。
- 详细修复见 [更新记录](CHANGELOG.md)。公开提交从 V5.1 快照开始，不包含早期本地迭代记录。
