# matlab-shell

基于 `uv` + Python 的终端交互式 MATLAB CLI 项目。

## 开发、构建与测试

- 环境、命令和发版顺序统一见 [开发与发版](docs/development.md)。
- `dist/` 仅存构建产物；构建先在同级暂存、校验，再替换。验证产物替换、失败恢复或安装升级时，只用临时工作目录和虚拟用户数据，不动真实 `dist/`、配置、历史或 PATH。
- 常规自动测试不连接 MATLAB。发布前由维护者在可用的真实 MATLAB 环境中手动核对实际使用，记录平台、版本与结果，不把离线检查当作连接实测。
## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues (`muzijin701/matlab-shell`) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the five default triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` created lazily). See `docs/agents/domain.md`.
