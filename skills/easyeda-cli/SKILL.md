---
name: easyeda-cli
description: 用嘉立创 EDA 专业版（EasyEDA Pro）官方 CLI 连接和排查会话、调用 eda.*、选料核算 BOM、绘制原理图、布局布线 PCB、审查和验证设计。
---

手册根目录取环境变量 `EDA_WORKFLOW_ROOT`，未设置时从本文件向上找同时含 `AGENTS.md` 和 `tools/eda_cli.py` 的仓库。
先读 `AGENTS.md` 和 `docs/EDA工具手册-官方CLI-跨项目版.md` 的 §0、§1、§4。设计与审查再读 `docs/EDA作业通用手册-跨项目版.md`，PCB 作业加读 `docs/PCB操作手册-跨项目版.md`。
新建或换板设计先按“新板五问”确认并按板记录，再做成本预查。续做先读本板记录。
操作编辑器前在仓库根目录运行 `python -X utf8 tools/eda_cli.py doctor` 和 `python -X utf8 tools/eda_cli.py sessions`。写前核对会话、工程及文档 UUID。
写后独立回读，按任务核查排版、网表和 DRC。超时先核实实际结果，避免重复写入。
