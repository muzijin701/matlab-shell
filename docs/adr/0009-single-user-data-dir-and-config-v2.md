---
status: accepted
---

# 统一单一用户数据目录、配置格式 v2 与只读查询

[English](0009-single-user-data-dir-and-config-v2.en.md)

取代 [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.md) 的双层便携/安装模式与 `version: 1` 配置结构，以及 [ADR-0008](0008-strict-portable-lock-and-guarded-release.md) 的便携目录锁定与 `dist/` 便携数据保留检查；继续沿用 ADR-0008 的受保护发布流水线与同级暂存原子替换 `dist/` 机制。

## 决策

1. **单一用户数据目录**：取消程序旁 `data/` 便携模式。对同一系统用户，**免安装版**、一键脚本、Scoop、Homebrew 与源码运行默认共用 `~/.matlab-shell/`，仅接受 `--data-dir <路径>` 覆盖（不提供同类环境变量）。相对路径以发出命令时的工作目录为准；拒绝符号链接与 Windows 重解析点；校验失败直接报错退出而不回退默认目录。
2. **只读命令行查询**：在 TTY 检查前处理 `--help`/`-h`、`--version`/`-v` 和 `--paths`（支持组合 `--data-dir`），直接输出到标准输出并退出 `0`，不创建目录、配置、日志或探测文件，不修改权限或升级配置。
3. **配置格式版本 2 与原地自动升级**：`config.json` 的 `version` 保持独立正整数并升至 `2`，外观配置统一为 `ui.appearance`（`system` / `light` / `dark`）。正常启动遇到 `version: 1`（含 `ui.theme`）时，严格校验旧结构并在内存中转换、校验通过后直接原子替换原文件（不留备份）；`version: 2` 直接读取不重写；更高未知版本拒绝启动以防降级覆盖；任何校验或转换失败保留原文件不动并给出修复指引。
4. **系统账号隔离与多开容错**：macOS / Linux 以 `0700`/`0600` 创建并收紧应用自有敏感文件（不跟随符号链接）；Windows 依托用户主目录隔离并在 `--data-dir` 位于主目录外时给出权限自查提醒。`matlab-shell` 允许多开，配置原子写回、**命令历史**追加与 1 MiB **运行日志**轮换（单份 `.prev`）均容忍多进程并发竞争。
5. **共享发布包与加固发布流水线**：**发布包**不再内置 `data/`，构建脚本不再检查 `dist/` 中的旧 `data/`；安装脚本移除 `data/` 清理，`install.ps1` 在 Windows ARM64 上优先原生包并在系统支持 x64 模拟时提示回退 `windows-x86_64.zip`，`install.sh` 统一使用 `cp -RP`。工作流将外部 Action 固定到 40 位提交 SHA，并在构建前置门禁中校验版本号与双语 `CHANGELOG` 提取。

## 影响

- 用户移动程序或切换安装渠道后天然沿用 `~/.matlab-shell/` 中的配置与历史；旧版程序旁 `data/` 需由用户手动备份并复制到 `~/.matlab-shell/`。
- 重新运行本地构建会完整替换 `dist/`，用户须避免将个人数据保留在 `dist/` 中。
