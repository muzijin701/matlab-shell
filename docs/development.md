# 开发与发版

[English](development.en.md)

## 开发环境

安装 [uv](https://docs.astral.sh/uv/)，推荐使用 Python 3.11。需要连接 MATLAB 时，请安装并激活本机 MATLAB R2023b 或更新版本。源代码所用的 Python 必须与 MATLAB 版本匹配：R2023b–R2024a 最高支持 3.11，R2024b–R2025b 最高支持 3.12，R2026a 支持 3.11–3.13。独立发布包自带 Python 3.11。

在仓库根目录运行：

```sh
uv sync --locked
uv run --locked msh
```

## 本地验证

```sh
uv run --locked ruff check .
uv run --locked pytest -m "not matlab"
```

离线测试不启动 MATLAB。维护者在目标平台有真实 MATLAB 时，手动验证 `msh` 启动、一次求值、退出以及已打开会话的连接和断开。可以额外运行显式启用的 MATLAB 测试，参见 `tests/test_matlab_smoke.py`。记录平台、MATLAB 版本和实际结果；未手动测试的平台不要标为已实测。

## 构建发布包

```sh
uv run --locked python scripts/build_release.py
```

每次只构建当前平台。打包脚本在 `dist/` 同级的私有暂存目录生成压缩包、解包检查副本和 `SHA256SUMS.txt`，成功后整目录替换 `dist/`。因此成功结果不混入旧平台包；失败时保留上次成功的输出。`dist/` 是可替换的构建产物目录，不放用户数据或手工归档。若曾从 `dist/` 中的便携副本运行过，先退出程序，并将 `data/` 备份或移到 `dist/` 外。发现非空或链接的 `data/` 时，脚本会拒绝替换。若替换失败且无法恢复，脚本会打印保留上次产物的备份路径。

可用实际生成的发布包做隔离安装及升级检查，示例：

```sh
uv run --locked python scripts/verify_release.py smoke dist/<发布包文件名> <版本号>
```

在实际执行前，用本次构建输出的文件名和版本号替换尖括号占位文字。此检查用临时目录，不修改真实用户数据或 PATH，不会启动 MATLAB。

## 发版顺序

版本标签必须与 `pyproject.toml` 一致。发布流程先在支持的平台构建并检查启动和升级，再按预期附件清单复核全部 SHA-256，最后公开 GitHub Release。每个平台只发一份压缩包，手动下载、Scoop、Homebrew 和安装脚本都引用对应的同一份包。Release 和校验值可下载后，才更新 Scoop 和 Homebrew 清单。
