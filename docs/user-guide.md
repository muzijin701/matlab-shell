# matlab-shell (`msh`) 使用指南

[English](user-guide.en.md)

`matlab-shell`（命令简写 `msh`）让你直接在终端里运行 MATLAB 代码、浏览文件、查看变量和编辑文本，不用打开庞大的 MATLAB 桌面窗口。

---

## 一、安装与验证

常规安装只需按 [README 的安装步骤](../README.md#安装) 操作。使用 `msh --version`（或 `msh -v`）和 `msh --paths` 确认命令与路径可用。

若通过 `MATLAB_SHELL_INSTALL_DIR` 自定义一键脚本的安装位置，请选择空目录或原有的 `matlab-shell` 安装目录。脚本不会覆盖含其他文件的目录。

### 从源码运行

没有对应发布包，或要从源码运行时，请按[开发说明](development.md#开发环境)操作。

---

## 二、打开界面并上手使用

直接在终端运行 `msh`（或 `matlab-shell`）即可进入交互界面：左侧是**文件列表**和**工作区变量**，右侧是**命令区**（窗口较窄时，点击左侧顶部的 `Files` / `Workspace` 标签即可切换）。鼠标点哪个区域，就可以直接操作哪个区域。

### 1. 浏览与切换目录

- 双击文件夹切换当前工作目录。点击文件夹旁的箭头展开或收起子目录。
- 在右侧 `>>` 输入 `cd 路径` 同样会自动同步左侧文件列表。

### 2. 查看工作区变量

- 左侧工作区按**变量名 / 尺寸与类型 / 简短预览**整齐展示当前变量。
- 双击变量会在命令区打印其完整内容，并保留 `ans`。

### 3. 查看与编辑文件

- 双击任意纯文本文件（或在命令区输入 `.open 文件路径`），会在命令区上方打开**内置编辑器**（支持打开已存在且不超过 2 MB 的纯文本文件，128 KB 以内启用深/浅双主题高对比度语法高亮，更大文件自动切换纯文本保持流畅；不支持二进制文件；UTF-16 文件需带有 BOM 才可保证准确识别）。
- 需要新建文件时，可直接用 `!` 调用系统命令（例如 `!touch demo.m` 或 `!type nul > demo.m`）后再 `.open` 打开。
- 运行 `.m` 脚本不需要额外快捷键，直接在命令区输入脚本名（如 `demo`）或 `run('demo.m')` 即可。

**编辑区常用按键与工具栏**（支持 `micro` 风格单文件快捷键，仅在编辑区生效）：

| 操作 | 按键 / 方式 |
|---|---|
| 保存文件（保留原编码、BOM 与换行） | 点击工具栏 `Save`、按 `Ctrl+S` 或输入 `.save` |
| 关闭编辑器（有 `●` 未保存标记时会提示确认） | 点击 `Close`、按 `Ctrl+Q` / `Ctrl+W` 或输入 `.close` |
| 撤销 / 重做 | 点击 `Edit ▾` 中的 `Undo` / `Redo`，或按 `Ctrl+Z` / `Ctrl+Y` |
| 复制 / 剪切 / 粘贴 / 全选 | 点击 `Edit ▾` 中的对应动作，或按 `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+A` |
| 整行剪切 / 复制当前行或选区 | 按 `Ctrl+K` 剪切整行；按 `Ctrl+D` 或点击 `Duplicate` 复制当前行/选区 |
| 上下移动行 / 切换注释 | 按 `Alt+↑` / `Alt+↓` 上下移动行；按 `Alt+/` 或点击 `Comment` 切换行注释 |
| 页内查找与跳转 match | 点击 `Find` 或按 `Ctrl+F` 搜索，`Next`/`Prev` 或关闭查找条后按 `Ctrl+N`/`Ctrl+P` 跳转；`Esc` 关闭查找条 |
| 跳转到指定行号 | 点击 `Edit ▾` 中的 `Go to line` 或按 `Ctrl+L`，输入行号回车 |
| 选区、文件首尾与缩进 | 鼠标拖选、`Shift+方向键` 或 `Ctrl+Shift+←/→`；`Ctrl+Home`/`Ctrl+End` 跳首尾；`Tab`/`Shift+Tab` 缩进 |
| 回到命令行 | 点击命令区，或按 `Esc`（有选区或菜单打开时先关闭） |

编辑器打开时，命令区通常占 8–16 行，输出在区内滚动。终端太矮时可点击 `Command` / `Editor` 切换。

### 4. 命令区常用技巧

- **自动续行**：括号未闭合、行尾有 `...` 或 `if`/`for`/`function` 等未写 `end` 时按 `Enter` 自动换行续写（输入行自动显示 `... `，提交后保持干净对齐便于复制）；需要手动换行按 `Alt+Enter`。
- **Tab 补全**：按 `Tab` 自动补全点号命令、引号内或 `.open` 后的路径、`!` 后的文件路径、工作区变量、当前目录 `.m` 文件和常用关键字。
- **翻看历史**：用鼠标滚轮或 `PageUp` / `PageDown` 翻看历史输出；按 `↑`/`↓` 或 `Ctrl+R` 查找以前输入过的命令。
- **系统命令、清屏、中断与外观**。行首加 `!` 执行系统命令，输入 `clc` 清屏。命令区的 `Ctrl+C` 清空输入或中断计算，运行时也可点击状态栏 `Interrupt`。点击状态栏右侧 `Auto` / `Light` / `Dark` 可即时切换深浅外观。输入 `exit`、`quit` 或在空白命令输入时按 `Ctrl+D` 退出。

---

## 三、常用启动命令

| 想做什么 | 命令示例 | 说明 |
|---|---|---|
| 打开交互界面 | `msh` | 启动 MATLAB 并自动切换到当前终端目录 |
| 连接已打开的 MATLAB | `msh --attach` | 免等待冷启动，直接连入桌面 MATLAB |
| 连接并同步工作目录 | `msh --attach MySession --cd` | 把 MATLAB 当前目录切换到终端目录 |
| 临时指定 MATLAB 路径 | `msh --matlab-root "C:\Program Files\MATLAB\R2026a"` | 临时覆盖默认自动查找路径 |
| 开关原生绘图窗口 | `msh --no-figure` / `msh --figure` | 禁止或强制开启 MATLAB Figure 弹窗 |
| 指定本次数据目录 | `msh --data-dir ./my-data` | 临时使用指定目录存放配置、历史与日志（相对路径按当前目录解析） |
| 查看程序与数据路径 | `msh --paths` / `msh --data-dir ./my-data --paths` | 只读查询程序目录、数据目录、配置与日志路径并退出（无需交互终端） |
| 查看版本或帮助 | `msh -v` / `msh --version` / `msh -h` / `msh --help` | 只读输出版本或帮助后退出（不创建或修改任何文件） |

> 提示：`msh` 仅支持交互式终端。无交互脚本或管道请直接使用 MATLAB 自带的 `matlab -batch`。

---

## 四、连接已经打开的 MATLAB

如果你想保留桌面 MATLAB 里已有的数据，或省去重新启动 MATLAB 的时间：

1. 在已打开的 MATLAB 命令行窗口中执行一次共享命令（也可起个名字）：
   ```matlab
   matlab.engine.shareEngine
   % 或指定名称：
   matlab.engine.shareEngine('MySession')
   ```
2. 在终端接入：
   ```powershell
   msh --attach                 # 只有 1 个时直接连接；多个时弹窗编号选择（Ctrl+C 可取消）
   msh --attach MySession       # 按名称连接
   msh --attach MySession --cd  # 连接并把 MATLAB 目录同步到当前终端目录
   ```
3. 连接后，两边共享同一个工作区和工作目录（目录或变量在桌面变动后约 1 秒内会自动刷新到面板）；在终端输入 `clc` 也会同步清空桌面 MATLAB 的命令窗口。退出 `msh` 时只会安全断开，不会关闭外部 MATLAB。

---

## 五、常用点号命令

在 `>>` 提示符下输入以 `.` 开头的控制命令，用来管理当前界面与会话：

| 命令 | 作用 |
|---|---|
| `.help` | 查看命令与操作提示 |
| `.open <路径>` | 在编辑器打开已有的纯文本文件 |
| `.save` | 保存当前正在编辑的文件 |
| `.close` | 关闭当前编辑器（有未保存改动会提示确认） |
| `.vars` | 在命令区打印当前工作区变量清单 |
| `.sessions` | 列出当前可连接的共享 MATLAB 会话 |
| `.attach [名称]` | 切换到指定的共享 MATLAB 会话 |
| `.info` | 显示当前连接的 MATLAB 路径、版本、工作目录及数据/配置/日志路径 |
| `.exit` | 退出界面（若为共享会话则仅断开连接） |

---

## 六、数据目录与配置（一般无需设置）

开箱即用。`matlab-shell` 将只读的**程序目录**与**数据目录**分离，首次正常启动会在数据目录创建 `config.json` 和**命令历史**。对同一系统用户，**免安装版**、一键脚本（Windows 默认 `%LOCALAPPDATA%\Programs\matlab-shell`，macOS / Linux 默认 `~/.local/share/matlab-shell` 并在 `~/.local/bin` 创建链接）、Scoop、Homebrew 和源码运行默认都使用 `~/.matlab-shell`（Windows：`%USERPROFILE%\.matlab-shell`），程序旁新建 `data/` 不会改变数据位置。

需要隔离测试或多套配置时，可传 `--data-dir <路径>`（不提供同类环境变量）。相对路径以发出命令时的工作目录为准；目标路径拒绝符号链接与 Windows 重解析点，不可写或非法时直接报错退出，不会静默回退到默认目录。`--help`/`-h`、`--version`/`-v` 和 `--paths` 为纯只读查询，无需交互终端，也不会创建目录、探测文件或改写配置。

- **多开支持**：`matlab-shell` 允许多实例同时运行，配置写入、命令历史追加和运行日志轮换均兼容并发访问。
- **权限隔离**：macOS / Linux 自动以 `0700`/`0600` 创建并收紧应用自有目录与敏感文件（不跟随符号链接）；Windows 默认依托用户主目录隔离，当 `--data-dir` 指向用户主目录之外时会在启动时提示核对目录权限。

### 升级与旧数据迁移

- **已在 `~/.matlab-shell` 中的用户**：无需搬动目录。原有 `version: 1` 的 `config.json`（含 `ui.theme`）会在首次正常启动时自动校验并原地原子升级为 `version: 2`（迁入 `ui.appearance`，不生成备份文件）。
- **旧版便携 `data/`（`0.3.0`–`0.3.1`）用户**：新版不再扫描或自动搬移程序旁的 `data/`。请先退出 `matlab-shell`，备份旧 `data/`（若 `~/.matlab-shell` 已有数据请分别备份），将需要保留的 `config.json` 和 `history.txt` 手动复制到 `~/.matlab-shell`，启动新版确认正常后再决定是否删除旧程序文件夹。
- **更早版本（`0.2.1` 及以前）**：旧版 `config.toml`、`appearance.json` 与旧系统目录（Windows `%APPDATA%\matlab-shell` / `%LOCALAPPDATA%\matlab-shell`，macOS `~/Library/Application Support/matlab-shell`，Linux `~/.config/matlab-shell` / `~/.local/share/matlab-shell`）不会自动迁移，请参考下方示例在新 `config.json` 中手动补填所需配置。若旧版 Windows 脚本安装仍占优先，请从用户 `PATH` 中移除 `%LOCALAPPDATA%\matlab-shell\bin` 后重开终端。

### 配置和日志

`config.json` 的 `version` 为独立正整数**配置格式版本**（当前为 `2`）。配置项均可省略，切换界面**外观模式**时会自动原子写回：

```json
{
  "version": 2,
  "matlab": {
    "root": "C:\\Program Files\\MATLAB\\R2026a",
    "no_figure": false
  },
  "ui": {
    "appearance": "system",
    "editing_mode": "emacs"
  },
  "logging": {
    "level": "info"
  }
}
```

查找 MATLAB 的优先级为：`--matlab-root` 参数 > `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` 环境变量 > `config.json` > `PATH` > 系统默认安装目录 / Windows 注册表（自动选最新可用版本）。`config.json` 损坏、存在未知键/重复键或格式版本高于当前软件支持上限（如 `> 2`）时，程序会保留原文件不动并停止启动；用户可按提示定位行号/键名修复后重试，或改名备份后重启生成默认配置，无需删除整个数据目录。

**运行日志**写入数据目录的 `logs/app.log`；运行期间达到 1 MiB 后自动原子轮换为唯一一份 `app.log.prev`（总上限约 2 MiB），并始终保留**命令历史** `history.txt`。日志不会写入标准输出或错误输出，也不会记录 MATLAB 代码、执行结果、工作区变量值或编辑器文件内容。可在配置的 `logging.level` 或环境变量 `MATLAB_SHELL_LOG_LEVEL` 中设置 `debug`、`info`、`warning` 或 `error`。

---

## 七、常见问题

- **提示找不到 MATLAB 或版本不支持怎么办？**
  请确认已安装 **MATLAB R2023b 或更新版本**。若安装目录不在默认位置且未加入 `PATH`，可通过 `--matlab-root`、`MATLAB_SHELL_ROOT` 或 `config.json` 指定 MATLAB 根目录。
- **为什么 `input()` 和 `keyboard` 不能在终端里交互输入？**
  受底层无桌面引擎限制，无法从终端读取标准输入。调试代码请改用 `disp`/`fprintf` 或直接在工作区与命令区查看变量；需要输入参数时请改写成函数参数或提前在工作区赋值。
- **为什么 `.m` 脚本里的 `clc` 或桌面端的 `clc` 没有清空 `msh`？**
  只有直接在 `msh` 的 `>>` 提示符单独输入 `clc` 才会清空当前命令区（并在共享会话下同步清空桌面 MATLAB）；脚本内部的 `clc` 以及桌面端主动执行的 `clc` 不会触发终端清屏。
- **不想运行画图脚本时不停弹出 Figure 窗口怎么办？**
  启动时加上 `--no-figure`，或在 `config.json` 的 `matlab.no_figure` 中设置 `true`；临时需要看图时再传 `--figure` 覆盖即可。
