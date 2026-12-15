---
name: easyeda-api
description: 用嘉立创 EDA 专业版（EasyEDA Pro）官方 CLI 连接编辑器、定位工程和图页、调用 eda.* API、排查会话或验证设计数据。
---

手册根目录取环境变量 `EDA_WORKFLOW_ROOT`，未设置时从本文件向上找同时含 `AGENTS.md` 和 `tools/eda_cli.py` 的仓库。
先读 `AGENTS.md` 和 `docs/EDA工具手册-官方CLI-跨项目版.md` 的 §0、§1、§4。新建或换板设计先执行通用手册的“新板五问”。
在手册根目录运行 `python -X utf8 tools/eda_cli.py doctor` 和 `python -X utf8 tools/eda_cli.py sessions`，接口以本机 CLI 的 `doc api`、`doc format` 为准。
写前核对会话、工程和文档 UUID。写后独立回读并按手册验收。超时先核实实际结果，避免重复写入。
