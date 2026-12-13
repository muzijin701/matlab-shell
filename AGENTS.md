# matlab-shell

基于 `uv` 与 Python 的终端交互式 MATLAB CLI 项目。

## 先读

- **用户文档**：[README.md](README.md)（英文版 [README.en.md](README.en.md)）、[使用指南](docs/user-guide.md)。
- **领域文档**：单上下文布局，见 [词汇表](GLOSSARY.md)、[架构决策](docs/adr/) 与 [领域指南](docs/agents/domain.md)。
- **开发与发版**：环境、检查、打包与发版顺序统一见 [开发与发版](docs/development.md)。
- **版本记录**：根目录双语 [CHANGELOG.md](CHANGELOG.md) / [CHANGELOG.en.md](CHANGELOG.en.md)。

## 运行时与数据约定

- 所有渠道共用单一**数据目录** `~/.matlab-shell/`，仅接受 `--data-dir <路径>` 覆盖（不设同类环境变量）；相对路径以启动命令时的工作目录为准，拒绝符号链接与 Windows 重解析点，校验失败即退出而不回退默认目录。
- 只读查询（`--help`/`-h`、`--version`/`-v`、`--paths`）必须在 TTY 检查前执行，不得创建目录、配置、日志或临时探测文件，不得修改权限或升级配置。
- `config.json` 采用独立的整数**配置格式版本**（当前 `version: 2`，外观键为 `ui.appearance`）；正常启动时自动校验并原地原子升级 `version: 1`（不生成备份文件），拒绝降级覆盖更高版本，校验或转换失败时保留原文件。
- macOS / Linux 以 `0700`/`0600` 创建并收紧应用自有敏感文件；Windows 依托用户主目录隔离并在 `--data-dir` 位于主目录之外时提示自查权限。`matlab-shell` 允许多开，配置写入、命令历史追加与 1 MiB 日志轮换（单份 `.prev`）须容忍多进程竞争。

## 开发、构建与测试

- `dist/` 仅存可替换构建产物；发布包不含 `data/`。构建先在同级暂存、校验，再整目录替换 `dist/`。验证产物替换、失败恢复或安装升级时，只用临时工作目录和虚拟用户数据，不动真实 `dist/`、配置、历史或 PATH。
- 常规自动测试不连接 MATLAB。发布前由维护者在可用的真实 MATLAB 环境中手动核对实际使用，记录平台、版本与结果，不把离线检查当作连接实测。
- 文档改动须遵循中英双语约定（`AGENTS.md`、`.github/` 除外），中文互链 `.md`、英文互链 `.en.md`。

## Agent skills

- **Issue tracker**：使用本仓库 GitHub Issues（`muzijin701/matlab-shell`）与 `gh` CLI；读写前先读 [Issue 规则](docs/agents/issue-tracker.md)。
- **Triage labels**：使用五个默认状态标签与 `bug` / `enhancement` 类别标签；详见 [标签规则](docs/agents/triage-labels.md)。
- **Domain docs**：单上下文布局，术语与决策维护见 [领域指南](docs/agents/domain.md)。
