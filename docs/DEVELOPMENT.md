# 开发与测试

面向想参与 SubStudio 开发的贡献者。面向使用者的说明见 [README](../README.md) 与 [desktop/使用说明.txt](../desktop/使用说明.txt)。

## 环境要求

- Windows x64。Steam 自动发现（注册表）、进程检查等依赖 Windows API，`pywin32` 也只在 Windows 安装。
- Python 3.12–3.14：[pyproject.toml](../pyproject.toml) 要求 `>=3.12,<3.15`，发布脚本固定使用 3.13.14。
- [uv](https://docs.astral.sh/uv/)：创建虚拟环境、安装依赖和运行命令，依赖版本由 [uv.lock](../uv.lock) 锁定。
- 《潜渊症》游戏本体：完整测试需要；下面的「无游戏测试子集」不需要。
- 完整测试另需 Playwright Chromium（无头渲染与界面测试）和 PowerShell 7.4+（读取战役存档、发布脚本）。

## 准备环境

在仓库根目录执行：

```powershell
uv sync --frozen --python 3.13
```

`blueprint.find_game()` 默认自动查找游戏：读取 Steam 注册表取得库目录，再扫描 `steamapps/libraryfolders.vdf`。也可以用环境变量 `BAROTRAUMA_DIR` 显式指定，值为包含 `Barotrauma.exe` 的文件夹：

```powershell
$env:BAROTRAUMA_DIR = "D:\SteamLibrary\steamapps\common\Barotrauma"
```

## 从源码运行

在仓库根目录启动本地编辑服务（Starlette + Uvicorn，只监听本机）：

```powershell
uv run python server.py --game $env:BAROTRAUMA_DIR --projects "$env:TEMP\SubStudio-Projects"
```

- `--game`：游戏目录，默认取 `BAROTRAUMA_DIR`，未设置时用自动发现的结果。
- `--projects`：蓝图库目录。源码运行时省略则默认是仓库根目录下的 `Projects/`。
- `--port`：监听端口，默认 `18470`。
- `--idle`：无请求且没有未保存修改时自动退出的秒数，`0`（默认）表示保持运行。

启动后，默认在浏览器打开 `http://127.0.0.1:18470/` 即可使用；桌面壳加载的也是这个地址。

`agent.py` 是命令行与 MCP 的入口：`uv run python agent.py --help` 可查看 `survey`、`snapshot`、`generate`、`call` 等子命令，`uv run python agent.py mcp` 启动 MCP stdio 服务。它通过本地 HTTP 与编辑服务通信（端口默认 18470，可用环境变量 `SUBSTUDIO_PORT` 调整），服务未运行时会自动启动 `server.py`。界面和 Agent 改的是同一张蓝图，共用撤销记录。打包版由 [Agent.cmd](../Agent.cmd) 调用同一入口。

## 测试

测试基于标准库 `unittest`，从仓库根目录运行。

无游戏测试子集（合成夹具，不需要安装游戏和 Chromium，日常改动先跑这一组）：

```powershell
uv run python -m unittest tests.test_blueprint tests.test_blueprint_checks tests.test_crew_paths tests.test_harbor tests.test_ranges tests.test_mod_loader tests.test_stack
```

共 36 个用例，约 1 秒；其中 `test_installed_game_loads_all_types` 需要游戏 DLL 与 PowerShell 7，环境不满足时自动跳过。

也可以只跑某个模块或按文件名模式发现：

```powershell
uv run python -m unittest tests.test_harbor -v
uv run python -m unittest discover -s tests -t . -p "test_blueprint*.py"
```

`tests/__init__.py` 让 `tests` 成为可导入的包，`-t .` 才能以仓库根为顶层目录发现测试；缺少它时 `unittest discover` 会报 `Start directory is not importable`。

全量测试要先安装无头浏览器（首次需要下载），再执行 discover：

```powershell
uv run python -m playwright install --only-shell chromium
uv run python -m unittest discover -s tests -t . -v
```

测试分两类：

- **无游戏测试**：在临时目录里用合成 XML 构造游戏目录、内容包和蓝图，不依赖安装的游戏。
- **需要游戏的测试**：例如 [tests/test_editor.py](../tests/test_editor.py) 会检查 `Content/Submarines/Dugong.sub` 是否存在，缺失时整个测试类通过 `@unittest.skipUnless` 自动跳过，不会失败。这类测试覆盖真实游戏资产加载、界面交互与渲染。

即便不装游戏，导入 `blueprint` 时仍会执行 `find_game()`；机器上没有 Steam 注册表又没装游戏时，可先设置 `$env:BAROTRAUMA_DIR = "$env:TEMP\no-game"` 再跑无游戏子集。

## 模块地图

后端全部位于仓库根目录，为纯 Python：

| 模块 | 职责 |
|---|---|
| `server.py` | 本地编辑服务：`/api`、`/api/catalog`、`/api/campaign`、纹理/预览/HUD 资源与 `web/` 静态站点；`LocalEditor` 管理启动、就绪状态和本机来源校验。 |
| `studio.py` | `Studio` 编辑会话：打开/新建/保存蓝图、撤销重做（最多 60 步）、首选项、文件库与 Mod 列表的协调。 |
| `edits.py` | 批量编辑引擎：`apply()` 执行增删改、移动/旋转/缩放、复制粘贴（`Clipboard`）等操作；`describe()` 生成实体描述，`slot_capacity()` 计算堆叠容量。 |
| `scene.py` | `Scene`：把蓝图 XML 整理为场景数据（实体、舱室、设备、灯光、接线、物理尺寸），供前端渲染与查询。 |
| `catalog.py` | `Catalog`：读取原版和已启用 Mod 的内容包，汇总部件定义、图标、默认值、灯光与价格。 |
| `blueprint.py` | `.sub` 编解码、蓝图库 `Library`、名称校验、Steam 目录发现与版本读取、导出打包（`prepare_export` / `package_zip`）。 |
| `changes.py` | `describe_changes()`：对比编辑前后的场景，生成返回给界面和 Agent 的差异报告（`changes`、`omittedChanges`、`removed`、`noChange`）。 |
| `auto_hulls.py` | `generate_hulls()`：根据舱壁、门等的几何关系自动补全舱室，可限定范围、跳过间隙。 |
| `auto_waypoints.py` | `generate_waypoints()`：自动生成路径点网络，可调间距、生成艇外路径或重建普通路径点。 |
| `circuit_layout.py` | 电路整理与追踪：`arrange_circuit()` 负责网格布局与走线，`trace_signal()` 追踪信号和供电路径。 |
| `agent.py` | 命令行工具与 MCP stdio 服务，经本地 HTTP 与编辑服务共用同一会话。 |
| `renderer.py` | 用 Playwright 无头 Chromium 加载 `web/render.html` 渲染蓝图预览与截图；首次使用时自动安装 Chromium。 |
| `installation.py` | 运行位置与模式：`BASE`（代码目录）、`PORTABLE`（是否为解压版）、`service_id()` 服务指纹。 |
| `campaign_import.py` | 处理单人或联机 `.save`：调用 `desktop/ReadCampaign.ps1`（需 PowerShell 7.4+）解包战役存档，再交给 `campaign_output.py` 规划导出。 |

- `web/`：前端，无打包器的原生 ES Modules + CSS + Three.js（`web/vendor/` 已内置，不需要 npm）；`web/index.html` 是编辑器入口，`web/render.html` 供无头渲染。界面与错误文案为中文。
- `desktop/`：Windows 桌面壳（C# WinForms + WebView2），以及发布脚本 `Package.ps1`、战役读取脚本 `ReadCampaign.ps1` 和用户文档 `使用说明.txt`。
- `tests/`：`unittest` 测试套件；`js_runtime.py` 借用 Playwright 自带的 `node.exe` 运行 JS 几何单测，不需要浏览器。

其余模块：`arrangement.py`（对齐、分布、镜像）、`auto_layout.py`、`survey.py`（蓝图概览与查询）、`harbor.py`（港口模块）、`ship_settings.py`、`device_ranges.py`、`fabrication.py`、`game_ui.py`、`mod_loader.py`（已启用 Mod 读取）、`textures.py`、`preferences.py`、`selection_transform.py`、`skinpack.py`、`crew_paths.py`、`hull_checks.py`、`blueprint_checks.py`、`campaign_output.py`、`prefab_names.py`（部件中文名对照）。

## 发布

Windows x64 发行包由 [desktop/Package.ps1](../desktop/Package.ps1) 生成，需要 PowerShell 7.4+、.NET SDK、uv 和网络：

```powershell
pwsh -File desktop\Package.ps1 -Destination D:\out\SubStudio-win-x64.zip
```

脚本会编译自包含的 `SubStudio.exe`，并打包独立 Python 3.13.14 运行时、Playwright Chromium、PowerShell 运行时等，产物约 400 MB。只编译桌面壳可执行文件可用 [desktop/Publish.ps1](../desktop/Publish.ps1)。

**新增生产 `.py` 模块时，必须同步加入 `desktop/Package.ps1` 的 `$modules` 清单。** 打包脚本按清单逐个复制模块，漏掉时源码测试仍能通过，但发布版运行会报 `ModuleNotFoundError`。`web/` 同样按白名单复制：顶层只包含 `.html/.css/.js/.svg/.webp`，`web/vendor/` 只包含清单中的 4 个文件（`three.module.min.js`、`three.core.min.js`、`merge-geometries.js`、`Three-LICENSE.txt`）；新增其他资源或扩展名时要一并修改打包脚本。

## 贡献注意事项

- 测试使用标准库 `unittest`，不要引入 pytest 等新依赖（除非先与维护者商定）。
- 优先使用合成夹具（临时目录 + 最小 XML）；必须依赖真实游戏资产的测试用 `@unittest.skipUnless(...)` 包裹，让没有游戏的环境自动跳过而不是失败。
- 界面文案与错误信息沿用中文。
- 不要提交游戏资产、`.sub`/`.save` 存档、`Projects/`、`Save/`、`.venv/`、`__pycache__/` 等（`.gitignore` 已覆盖，避免用 `git add -f` 强制加入）。
- 保持改动小而单一，PR 中写清动机、改动文件、运行过的测试命令与结果。
