# easyeda-ai-workflow

[![check](https://github.com/YukiHalo/easyeda-ai-workflow/actions/workflows/check.yml/badge.svg)](https://github.com/YukiHalo/easyeda-ai-workflow/actions/workflows/check.yml)

用嘉立创 EDA 专业版桌面客户端的**官方 CLI**，让 Codex、Claude Code 等 AI 在指定工程里画图、布线，并用网表和 DRC 核对每次改动。仓库提供跨项目操作手册、Python 工具和可重复验证的案例。

*Field notes and Python tools for EasyEDA Pro's official CLI: session-scoped schematic and PCB operations, netlist verification and independent review.*

本仓库由社区独立维护。嘉立创、JLCPCB、EasyEDA 的名称与商标归其所有者。

## 用之前先知道

- **脚本会直接改你打开的工程**：加件、连线、删件、改属性，然后保存。第一次用请在工程副本上试，或者先备份。
- CLI 的 `invoke` 会在本机编辑器执行 JavaScript。运行前审核脚本来源，每次按工程 UUID 锁定会话，写前再核对文档 UUID。
- **你正在界面里编辑时，不要让 AI 跑会切页的脚本**：只读脚本也会 `openDocument`，抢走你的前台标签页（工具手册 #51）。
- 手册里的结论大多带日期，实测版本见工具手册 §0.1。EDA 升级后个别结论可能失效，以你自己回读的结果为准。

## 里面有什么

| 路径 | 内容 |
|---|---|
| `docs/EDA工具手册-官方CLI-跨项目版.md` | **主手册**：官方 CLI 启动、会话选择、已知坑总索引（§1，自动生成）、调用速查、脚本索引（§2.14）、分批执行与回读（§4）、交叉审查（§6）、维护规矩（§7） |
| `docs/EDA工具手册-坑档案.md` | 每条坑的**全文**：现象、实证、正解，以及标签 / 静默 / 摘要 / 命中等元数据 |
| `docs/EDA作业通用手册-跨项目版.md` | 方法手册：改图纪律、电路检查判据、BOM、版式、PCB 分组、**审查方法（§9）**、ESP32-S3 专章 |
| `docs/PCB操作手册-跨项目版.md` | PCB 布局、布线、铺铜的方法，以及 PCB 侧 API 实测（§1.4） |
| `tools/project.py` | 项目配置加载：`--project` > 环境变量 `EDA_PROJECT` > 从当前目录向上找 `project.json` |
| [tools/eda_cli.py](tools/eda_cli.py) | 查客户端及会话，绑定工程运行脚本，独立回读结果 |
| `tools/v2_*.py` | 原理图作业脚本：建图、加件、接线、换件、避线寻路、几何三查、冻结门禁、注释 |
| `tools/safe_rename.py` | 改板、原理图、页、PCB 的名字，改前后核对没改错对象 |
| `tools/pcb_geom.py`、`tools/pcb_route_batch.py` | PCB 坐标 / 镜像 / 网表的纯函数；按批追加走线和过孔（默认只编译不执行，见 `tools/PCB_ROUTING.md`） |
| `tools/audit/` | 审查方自己拉数据、自己解析的参考实现，以及快照差异工具 `pcb_route_diff.py` |
| `tools/manual_index.py` | 从《坑档案》生成工具手册 §1 和档案开头的接口索引；`--check` 只检查 |
| `tools/check_public.py` | 公开前自查：本机路径、IP、邮箱、密钥、板子专属 id，以及本地禁词表 |
| `tools/install_hooks.py` | 给你的克隆装本地 git 钩子：每次提交自动跑上面的自查，有命中就拦下 |
| `templates/project_script.py` | 项目脚本样板：拷进**你自己的项目仓库**再改（只读核对 `project.json` 和当前工程对不对得上） |
| `project.example.json` | 项目配置模板 |
| `AGENTS.md` / `CLAUDE.md` | 给 AI 的入口（`CLAUDE.md` 只是引用 `AGENTS.md`） |

## 快速开始

安装嘉立创 EDA 专业版桌面客户端 **V4.1.70 或以上**及 Python 3.8 或以上，在客户端打开测试工程。国内版命令是 `lceda-pro`，国际版是 `easyeda-pro`；下列 Python 工具会寻找对应程序，也可用 `EDA_CLI` 指定程序绝对路径。[官方 CLI 指南](https://prodocs.lceda.cn/cn/api/guide/cli.html)

在本仓库根目录运行：

```bash
python -X utf8 tools/eda_cli.py doctor
python -X utf8 tools/eda_cli.py sessions
```

1. 核对客户端连通性、版本和会话列表。在多个窗口中选出目标工程，以工程 UUID 作身份依据。若同一工程开了两次，显式指定目标会话 ID。会话 ID 可能在窗口重开后改变。
2. 把 [project.example.json](project.example.json) 复制到**你的项目目录**，改名为 `project.json`，填入实际工程和图页 UUID。按 [项目脚本样板](templates/project_script.py) 所示加载；也可设置 `EDA_PROJECT` 指向配置，`EDA_SESSION` 指定会话。配置、工程和导出结果留在自己的项目。
3. 首次连接先在样板工程导出网表。已有设计迁移时，取同一版工程的旧冻结网表作逐脚比较。执行写入时用相同会话，检查写入返回、保存、独立回读和 DRC。接口签名用 `lceda-pro doc api --help` 查本机版本。
4. 让 Agent 从本仓库 [AGENTS.md](AGENTS.md) 进入作业流程。

## Agent 入口

| 入口 | 何时使用 |
|---|---|
| [easyeda-api](skills/easyeda-api/SKILL.md) | 连接官方 CLI，查会话、工程、文档和 API，排查调用问题 |
| [jlc-eda-drawing](skills/jlc-eda-drawing/SKILL.md) | 选料、画原理图、布局布线、审查与验收 |

让 Agent 直接读取仓库中的入口，或将所需目录复制到 Agent 的技能目录。复制安装时，给 Agent 设置环境变量 `EDA_WORKFLOW_ROOT`，值为本仓库的本地根目录。已有同名入口时先备份，更新时只替换 `SKILL.md`，保留原有参考资料。

两个入口都使用官方 CLI，无需启动旧桥接。具体流程以[操作手册](docs/EDA工具手册-官方CLI-跨项目版.md)为准。新建或换板设计先做[新板五问](docs/EDA作业通用手册-跨项目版.md#board-intake)。

## 三个真实客户端案例

安装桌面客户端后，在仓库根目录运行。第二、三个案例各自生成独立的本地样板工程并使用单独会话，样板需能从客户端系统库取得示例元件 C25804。离线单元测试另见下文。

| 案例 | 执行命令 | 验收依据 |
|---|---|---|
| 指定窗口导出网表 | `python -X utf8 examples/netlist.py --project-uuid "<工程UUID>" --page-uuid "<当前原理图页UUID>" --output "<新的输出文件>"` | 先在编辑器打开有连接的原理图，保持目标页为当前页。脚本核对工程与页，再核对导出网表身份、已连接引脚及文件 SHA。可加 `--session "<会话ID>"` 消除歧义。 |
| 整组移动原理图并回读 | `python -X utf8 examples/live_fixture.py schematic` | 对照预期位移、保存后的原生对象及前后逐脚连接。 |
| PCB 增加走线与过孔 | `python -X utf8 examples/live_fixture.py pcb` | 核对新增图元、层、几何与网络，并比较前后原生 DRC。 |

保留脚本输出的验证结果和样板路径；错误时根据实际回读核对现场，再决定是否补做。

## 和你自己的项目怎么配合

- 本仓库只放通用工具和样板。你的 `project.json` 和项目专用脚本，放在**你自己的项目仓库**里。
- 通用工具直接调用。项目专用脚本照 [`templates/project_script.py`](templates/project_script.py) 写，`import` 本仓库 `tools/` 的模块；不要把本仓库的脚本拷过去改。
- 项目里改出了通用的东西，先把项目数据剥成参数或 `project.json` 键，再提交回来。流程见 [`AGENTS.md`](AGENTS.md)「工具仓库和项目仓库的分工」。

## 审查怎么做

- **推荐：单会话子代理红队 + 对辩**（[通用手册 §9.7](docs/EDA作业通用手册-跨项目版.md)）。在同一个会话里开两个只读子代理独立审，结论回来后逐条对辩。不需要第二个 AI 工具。
- **备用：交叉审查**。用 Codex 等第二个 AI 做（通用手册 §9.1～§9.6、[工具手册 §6](docs/EDA工具手册-官方CLI-跨项目版.md)）。
- 两者可以叠加：子代理先审一轮，交叉审查做最后一道。

## 离线测试

不连 EDA、不联网：

```bash
python -X utf8 -m unittest discover -s tools -p "test_*.py"
python -X utf8 -m unittest discover -s tools/audit -p "test_*.py"
```

每次推送到 main、每个 Pull Request，GitHub Actions 都会在 Ubuntu 和 Windows 上自动跑这两组测试，外加公开自查（`tools/check_public.py`）和坑索引检查。配置在 `.github/workflows/check.yml`。

## 读手册前要知道

- 文档是简体中文。文中「用户」指操作 EDA 的人，「我 / 执行方」指执笔的 AI。
- 坑编号（①～㊿，之后是 #51、#52…）和章节号都**冻结**，只增不改。所以有空号、个别小节位置不按顺序，都属正常。
- 坑分两层：
  - 工具手册 §1 是索引和摘要，由 `tools/manual_index.py` 生成；
  - 全文在《坑档案》里。
- 要调某个接口前，先在《坑档案》开头的接口索引里搜一下接口名。

## 参与维护

- 新踩的坑当天写进《坑档案》（带日期、EDA 版本和实证），然后跑 `python -X utf8 tools/manual_index.py` 重新生成 §1。§1 的生成段不要手改，`tools/test_manual_index.py` 会拦。
- 这是公开仓库，提交前跑 `python -X utf8 tools/check_public.py`，要零命中。
  更省事的做法：跑一次 `python -X utf8 tools/install_hooks.py`，以后每次 `git commit` 都会自动查。
  - 它查本机路径、IP、邮箱、密钥、板子专属 id。
  - 项目名、客户名这类禁词写在仓库根目录的 `.public-denylist.txt`，这个文件不进仓库。
- 设计数据不进本仓库：网表、`project.json`、审查抓取的数据、证据材料，都留在各自的项目目录里（`.gitignore` 已排除）。
- Pull Request 只收通用改进：不带任何项目数据，附上用合成数据写的测试。提 PR 时页面上有自查清单，照着勾一遍。维护者怎么审，见 `AGENTS.md`「审外部 Pull Request」。

## 许可证

- 代码（`tools/`、`templates/` 和 `examples/` 下的脚本）：[MIT](LICENSE)。
- 文档（`docs/` 下的手册，以及各处的 `*.md` 说明）：[CC BY 4.0](LICENSE-docs)。转载、改编请署名，并附上本仓库链接。
