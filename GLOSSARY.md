# matlab-shell 术语表

[English](GLOSSARY.en.md)

面向终端交互式 MATLAB 工作区（TUI）的领域术语定义，用于直接驱动本机 MATLAB 而不启动 MATLAB 桌面界面。

## 规范术语

**会话（Session）**：
绑定到一次 `matlab-shell` 运行的 MATLAB 执行环境，拥有独立的**工作区**和**会话工作目录**。
_避免使用_：引擎、实例、进程、内核

**托管会话（Managed Session）**：
由 `matlab-shell` 启动时创建、退出时自动关闭的**会话**。
_避免使用_：私有会话、独立会话、临时会话

**共享会话（Shared Session）**：
由外部 MATLAB 进程启动并公开供接入的**会话**；`matlab-shell` 按需连接，并在退出时安全断开而不关闭外部 MATLAB。
_避免使用_：远程会话、守护进程、持久会话

**工作区（Workspace）**：
**会话**的 MATLAB 基础工作区中驻留的内存变量集合，在连续命令间保持。
_避免使用_：作用域、环境、内存

**会话工作目录（Session Working Directory）**：
当前活跃**会话**的 MATLAB 工作目录（对应 `pwd` 返回值）。

**程序目录（Program Directory）**：
存放 `matlab-shell` 可执行文件、随包运行依赖与许可说明的安装或解压目录。软件在该目录只读时也能运行，个人配置、历史和日志另存。
_避免使用_：便携应用目录、工作目录、便携根目录

**数据目录（Data Directory）**：
保存 `matlab-shell` 配置、**命令历史**与**运行日志**的唯一用户数据根目录，默认位于用户主目录下的 `~/.matlab-shell`（可按需通过 `--data-dir` 指定）；无论通过哪种渠道获取或安装，默认均共用此目录。
_避免使用_：便携模式目录、安装模式目录、配置目录、缓存目录、状态目录

**运行日志（Application Log）**：
软件为排查故障而记录的运行信息（保存于 `<数据目录>/logs/app.log`），与**命令历史**分离。
_避免使用_：用户历史、操作历史

**配置格式版本（Configuration Schema Version）**：
标识 `config.json` 结构格式的独立正整数，仅在配置结构发生变更时递增，与软件发布版本号解耦。
_避免使用_：软件版本号、配置修订时间

**外观模式（Appearance Mode）**：
终端界面的明暗配色选择（`system` 跟随系统、`light` 浅色或 `dark` 深色），保存于 `config.json` 的 `ui.appearance`。
_避免使用_：主题、皮肤、配色方案

**免安装版（No-Install Version）**：
用户将**发布包**解压后即可运行的软件。同一用户运行免安装版和安装版时，默认共用同一个**数据目录**。
_避免使用_：便携版、绿色版

**发布包（Release Package）**：
面向单个版本与单个平台的独立程序压缩包（`.zip` 或 `.tar.gz`），不含用户数据目录，供手动解压运行、一键安装脚本、Scoop 与 Homebrew 共同使用。
_避免使用_：完整包、独立发布包、发布压缩包、便携包

**构建暂存目录（Build Staging Directory）**：
构建进行中使用的私有临时工作目录，其内容尚未就绪分发。

**构建产物目录（Build Output Directory）**：
最近一次本地成功构建的可替换输出目录（`dist/`），不是**数据目录**。

**文件面板（Files Pane）**：
交互界面中以**会话工作目录**为根展示本地目录树的区域。

**工作区面板（Workspace Pane）**：
交互界面中展示当前活跃**会话****工作区**变量的区域。

**命令区（Command Area）**：
交互界面中包含**命令输入**与**命令输出**的区域。

**命令输入（Command Input）**：
**命令区**中供用户输入 MATLAB 语句与**点号命令**的可编辑区域。

**命令输出（Command Output）**：
**命令区**中的交互记录，包含已提交命令、MATLAB 输出以及 `matlab-shell` 提示信息。

**命令历史（Command History）**：
保存在本地、供**命令输入**回溯检索的历史命令列表。

**编辑器面板（Editor Pane）**：
交互界面中用于阅读和编辑纯文本文件的区域。

**点号命令（Meta-Command）**：
在交互提示符下以 `.` 开头输入的控制命令，用于管理 `matlab-shell` 或查看当前**会话**，不交给 MATLAB 求值。
_避免使用_：斜杠命令、魔法命令、内置命令

**拦截命令（Intercepted Command）**：
在交互提示符下单独输入时由 `matlab-shell` 特殊处理的 MATLAB 命令（`exit`、`quit` 或 `clc`），不按普通 MATLAB 代码透传。
_避免使用_：本地别名、Shell 内置、劫持命令
