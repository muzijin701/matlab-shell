# matlab-shell

基于 `uv` 与 Python 的终端交互式 MATLAB CLI 项目。

## 先读

- **用户文档**：[README.md](README.md)（英文版 [README.en.md](README.en.md)）、[使用指南](docs/user-guide.md)。
- **领域文档**：单上下文布局，见 [词汇表](GLOSSARY.md)、[架构决策](docs/adr/) 与 [领域指南](docs/agents/domain.md)。
- **开发与发版**：环境、检查、打包与发版顺序统一见 [开发与发版](docs/development.md)。
- **版本记录**：根目录双语 [CHANGELOG.md](CHANGELOG.md) / [CHANGELOG.en.md](CHANGELOG.en.md)。

## 开发、构建与测试

- `dist/` 仅存构建产物；构建先在同级暂存、校验，再替换。验证产物替换、失败恢复或安装升级时，只用临时工作目录和虚拟用户数据，不动真实 `dist/`、配置、历史或 PATH。
- 常规自动测试不连接 MATLAB。发布前由维护者在可用的真实 MATLAB 环境中手动核对实际使用，记录平台、版本与结果，不把离线检查当作连接实测。
- 文档改动须遵循中英双语约定（`AGENTS.md`、`.github/` 除外），中文互链 `.md`、英文互链 `.en.md`。

## Agent skills

- **Issue tracker**：使用本仓库 GitHub Issues（`muzijin701/matlab-shell`）与 `gh` CLI；读写前先读 [Issue 规则](docs/agents/issue-tracker.md)。
- **Triage labels**：使用五个默认状态标签与 `bug` / `enhancement` 类别标签；详见 [标签规则](docs/agents/triage-labels.md)。
- **Domain docs**：单上下文布局，术语与决策维护见 [领域指南](docs/agents/domain.md)。
