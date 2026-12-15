---
name: jlc-eda-drawing
description: 用嘉立创 EDA 专业版（EasyEDA Pro）官方 CLI 设计或审查电路，涵盖选料、BOM、原理图、PCB 布局布线及 DRC 验收。
---

手册根目录取环境变量 `EDA_WORKFLOW_ROOT`，未设置时从本文件向上找同时含 `AGENTS.md` 和 `tools/eda_cli.py` 的仓库。
先读 `AGENTS.md` 和 `docs/EDA工具手册-官方CLI-跨项目版.md` 的 §0、§1、§4。设计流程见 `docs/EDA作业通用手册-跨项目版.md`，PCB 作业再读 `docs/PCB操作手册-跨项目版.md`。
新建或换板设计必问“新板五问”，按板记录答案，再做成本预查与设计。续做先读本板记录。
按手册核对目标会话和文档再写入。保存后独立回读，检查排版、网表和 DRC，说明尚未验证的项目。
