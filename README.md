# Sub Studio

不用等待私募甲鱼超燃卡加载了！通过Substudio直接就能改潜艇、穿梭艇和站点。直接打开 `.sub`，也可以从单人或联机存档里提取蓝图。部件库会读取本机已启用的 Mod。

[**下载 Windows x64 版**](https://github.com/lym23312/Sub-Studio/releases/latest/download/SubStudio-win-x64.zip) · [使用说明](desktop/使用说明.txt)

电脑上需要装好《潜渊症》。完整解压后，双击 `SubStudio.exe`。

![生成舱室和路径点，反查供电线路，试装炮塔看射界](docs/blueprint.webp)

## 接入 MCP

在 `SubStudio.exe` 所在目录打开 PowerShell，运行下面的命令接入 Codex。

```powershell
codex mcp add substudio -- cmd.exe /d /c "$PWD\Agent.cmd" mcp
```

其他客户端选 `stdio`，命令填 `cmd.exe`，参数依次填 `/d`、`/c`、`Agent.cmd` 的完整路径、`mcp`。

AI 和你改的是同一张蓝图，按 `Ctrl+Z` 就能撤销。

![用同色船壳在艇底拼出 Hello](docs/mcp.webp)
