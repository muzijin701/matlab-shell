---
status: accepted
---

# Dynamically Load Local MATLAB Engine and Distribute Standalone CLI Binaries on Python 3.11

[简体中文](0002-dynamic-engine-loading-and-cli-distribution.md)

Instead of pinning a release-specific `matlabengine` package in `pyproject.toml` or bundling MATLAB binaries, `matlab-shell` discovers the user's local MATLAB installation at startup and dynamically loads its bundled Python engine bindings, targeting **MATLAB R2023b+** on a unified **Python 3.11** standalone runtime (`requires-python = ">=3.11,<3.14"`). This allows shipping self-contained executables in GitHub Releases alongside one-line install scripts, package managers (Scoop, Homebrew), and source development (`uv run`). ([ADR-0006](0006-tui-only-and-standalone-distribution.en.md) later dropped `uv tool` / `pipx` / `pip` global distribution.)

## Considered Options

- **Dynamic local engine loading + Python 3.11 standalone binaries (chosen)**: Python 3.11 is the widest single runtime still in security maintenance that officially spans **MATLAB R2023b–R2026b** (`R2023b` loads `matlabengineforpython3_11`; `R2024a–R2026b` load `matlabengineforpython_abi3`), while keeping `requires-python = ">=3.11,<3.14"` for source installs.
- **Python 3.12 standalone binaries**: Python 3.12 has a longer support window (October 2028 vs. October 2027), but MathWorks only added Python 3.12 support in **R2024b** (`matlabengine` `24.1` for R2024a explicitly rejects Python 3.12).
- **Pinning a PyPI `matlabengine==X.Y.*` dependency**: Couples the package to a single MATLAB release and breaks for users on other versions.
- **Bundling release-specific `matlabengine` binaries**: Multiplies release builds and artifact size across every MATLAB release.

## Consequences

- The project targets **MATLAB R2023b and later**. R2023b is the first release whose MATLAB Engine supports Python 3.11. [MathWorks Python compatibility](https://www.mathworks.com/support/requirements/python-compatibility.html)
- MathWorks' R2023b through R2025b Engine package sources locate the native Engine under `<matlabroot>/extern/engines/python/dist/matlab/engine/<arch>`. MathWorks documents directly importing the preinstalled package from `dist` starting in R2026a. The project keeps its direct loader. [R2023b Engine package](https://pypi.org/project/matlabengine/23.2.3/#files) · [R2025b Engine package](https://pypi.org/project/matlabengine/25.2.2/#files) · [Engine installation documentation](https://www.mathworks.com/help/matlab/matlab_external/install-the-matlab-engine-for-python.html)
- End-to-end execution has been verified on **Windows + MATLAB R2026a**. Direct loading on **R2023b–R2025b** and on **Linux / macOS** remains experimental. Older-release smoke tests are optional for the next release.
- Python 3.11 reaches end-of-life in **October 2027**, after which standalone release builds should migrate to Python 3.12+ (raising the standalone MATLAB floor to R2024b+ unless dual builds are introduced).
- Startup resolves the MATLAB root deterministically (`--matlab-root` → `MATLAB_SHELL_ROOT` / `MATLAB_ROOT` → `config.json` `matlab.root` per [ADR-0007](0007-two-tier-data-dir-single-config-and-file-logging.en.md) → `PATH` → OS default paths / Windows registry) before importing `matlab.engine`.
