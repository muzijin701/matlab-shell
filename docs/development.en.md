# Development and Releases

[简体中文](development.md)

## Development environment

Install [uv](https://docs.astral.sh/uv/); Python 3.11 is recommended. To connect to MATLAB, install and activate local MATLAB R2023b or later. Your source Python version must match MATLAB: R2023b–R2024a support up to Python 3.11, R2024b–R2025b up to 3.12, and R2026a supports 3.11–3.13. Standalone release bundles include Python 3.11.

Run from the repository root:

```sh
uv sync --locked
uv run --locked msh
```

## Local verification

```sh
uv run --locked ruff check .
uv run --locked pytest -m "not matlab"
```

Offline tests do not launch MATLAB. When maintainers have real MATLAB available on a target platform, manually verify `msh` startup, evaluation, exit, and attaching/detaching a shared session. You can also run the explicit MATLAB smoke test in `tests/test_matlab_smoke.py`. Record the platform, MATLAB version, and observed result; do not mark untested platforms as verified.

## Building release archives

```sh
uv run --locked python scripts/build_release.py
```

Each build targets the current platform only. The build script writes the release package (without any bundled `data/` directory), an unpacked verification copy, and `SHA256SUMS.txt` into a private sibling staging directory next to `dist/`, then replaces `dist/` atomically on success. Successful outputs never mix archives from older platforms, and failures preserve the previous good output. `dist/` is a replaceable build output directory and rebuilding clears previous contents inside `dist/`; if you ever stored old program data or pointed `--data-dir` inside `dist/`, back up any files you want to keep outside `dist/` before rebuilding. If replacement fails and cannot be rolled back, the script prints the backup path of the previous output.

To run an isolated install and upgrade smoke check against an actual built archive:

```sh
uv run --locked python scripts/verify_release.py smoke dist/<archive-filename> <version>
```

Replace the placeholders with the generated archive filename and version before running. This check uses temporary directories, leaves real user data and `PATH` untouched, and does not launch MATLAB.

## Release order

The Git tag version must match `pyproject.toml`, `src/matlab_shell/__init__.py`, `CHANGELOG.md`, and `CHANGELOG.en.md`. The release workflow verifies the tag, version, and bilingual changelog extraction upfront in its guard job, then builds on pinned platform runners, confirms no `data/` directory is bundled, runs isolated install/upgrade and `--version`/`-v`/`--paths` smoke tests, verifies all SHA-256 sums against the expected asset list, and publishes the GitHub Release. Each platform ships one shared release package used by manual downloads, Scoop, Homebrew, and installer scripts. Update Scoop and Homebrew package sources only after the Release and checksums are publicly downloadable.
