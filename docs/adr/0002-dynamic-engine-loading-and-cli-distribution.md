---
status: accepted
---

# 动态加载本机 MATLAB Engine 并基于 Python 3.11 分发独立 CLI 可执行文件

[English](0002-dynamic-engine-loading-and-cli-distribution.en.md)

`matlab-shell` 不在 `pyproject.toml` 中固定特定发行版的 `matlabengine` 包，也不随包捆绑 MATLAB 二进制文件，而是在启动时发现用户本机的 MATLAB 安装路径并动态加载其随附的 Python Engine 绑定，在统一的 **Python 3.11** 独立运行时上面向 **MATLAB R2023b+**（`requires-python = ">=3.11,<3.14"`）。这使得项目能够通过 GitHub Releases 分发自包含可执行文件，并配合一键安装脚本、包管理器（Scoop、Homebrew）与源码开发（`uv run`）使用。（[ADR-0006](0006-tui-only-and-standalone-distribution.md) 随后移除了 `uv tool` / `pipx` / `pip` 全局分发方式。）

## 备选方案

- **本机动态加载 + Python 3.11 独立可执行文件（已采纳）**：Python 3.11 是仍处于安全维护期、且官方覆盖范围最广的单一运行时，支持 **MATLAB R2023b–R2026b**（`R2023b` 加载 `matlabengineforpython3_11`；`R2024a–R2026b` 加载 `matlabengineforpython_abi3`），同时为源码安装保留 `requires-python = ">=3.11,<3.14"`。
- **Python 3.12 独立可执行文件**：Python 3.12 支持周期更长（2028 年 10 月 vs. 2027 年 10 月），但 MathWorks 直到 **R2024b** 才加入 Python 3.12 支持（对应 R2024a 的 `matlabengine` `24.1` 明确拒绝 Python 3.12）。
- **固定 PyPI 依赖 `matlabengine==X.Y.*`**：会将软件包与单一 MATLAB 发行版强耦合，导致其他版本用户无法使用。
- **捆绑各发行版专用 `matlabengine` 二进制文件**：会按 MATLAB 发行版成倍放大构建矩阵与产物尺寸。

## 影响

- 项目面向 **MATLAB R2023b 及更高版本**。R2023b 是首个 MATLAB Engine 支持 Python 3.11 的发行版。[MathWorks Python 兼容性](https://www.mathworks.com/support/requirements/python-compatibility.html)
- MathWorks R2023b 至 R2025b 的 Engine 包源码从 `<matlabroot>/extern/engines/python/dist/matlab/engine/<arch>` 定位原生 Engine；从 R2026a 起，MathWorks 在文档中明确支持直接从 `dist` 导入预装包。项目保留直接加载器。[R2023b Engine 包](https://pypi.org/project/matlabengine/23.2.3/#files) · [R2025b Engine 包](https://pypi.org/project/matlabengine/25.2.2/#files) · [Engine 安装文档](https://www.mathworks.com/help/matlab/matlab_external/install-the-matlab-engine-for-python.html)
- 端到端运行已在 **Windows + MATLAB R2026a** 上完成验证；在 **R2023b–R2025b** 以及 **Linux / macOS** 上的直接加载仍属实验性支持。旧版本冒烟测试在下一发布周期为可选项。
- Python 3.11 将于 **2027 年 10 月**结束生命周期，届时独立发布构建应迁移至 Python 3.12+（除非引入双版本构建，否则独立版的 MATLAB 最低版本将提升至 R2024b+）。
- 启动时在导入 `matlab.engine` 之前按确定顺序解析 MATLAB 根目录（`--matlab-root` → `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` → 按 [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.md) 读取 `config.json` 的 `matlab.root` → `PATH` → 系统默认路径 / Windows 注册表）。
