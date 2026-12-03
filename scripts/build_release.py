"""Build standalone Python 3.11 release archives for matlab-shell (`msh` + `matlab-shell`)."""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _platform_tag() -> str:
    sys_name = platform.system().lower()
    if sys_name == "darwin":
        sys_name = "macos"
    machine = platform.machine().lower()
    arch_map = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}
    arch = arch_map.get(machine, machine)
    return f"{sys_name}-{arch}"


def _write_sha256sums(dist_dir: Path, archive_path: Path) -> Path:
    with archive_path.open("rb") as archive:
        digest = hashlib.file_digest(archive, "sha256").hexdigest()
    sums_path = dist_dir / "SHA256SUMS.txt"
    sums_path.write_text(f"{digest}  {archive_path.name}\n", encoding="utf-8")
    return sums_path


def _linked(info: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & reparse_flag
    )


def _validate_old_dist(destination: Path) -> None:
    info = destination.lstat()
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Build output must be a real directory: {destination}")

    def check_data(data: Path) -> None:
        try:
            data_info = data.lstat()
        except FileNotFoundError:
            return
        if _linked(data_info) or not stat.S_ISDIR(data_info.st_mode) or next(data.iterdir(), None):
            raise ValueError(f"Preserving portable data; move it out of dist before building: {data}")

    check_data(destination / "data")
    for child in destination.iterdir():
        child_info = child.lstat()
        if _linked(child_info):
            raise ValueError(f"Refusing to replace dist containing a link: {child}")
        if child.name != "data" and stat.S_ISDIR(child_info.st_mode):
            check_data(child / "data")


def _publish_dist(staged: Path, destination: Path) -> None:
    """Replace generated files only after a complete build; restore a previous dist on failure."""
    if not os.path.lexists(destination):
        staged.rename(destination)
        return

    _validate_old_dist(destination)
    backup_root = Path(tempfile.mkdtemp(prefix=".dist-backup-", dir=destination.parent))
    backup = backup_root / "previous"
    try:
        destination.rename(backup)
    except BaseException:
        backup_root.rmdir()
        raise
    try:
        staged.rename(destination)
    except BaseException:
        try:
            backup.rename(destination)
        except OSError as rollback_error:
            message = f"Could not restore {destination}; previous output: {backup}"
            raise RuntimeError(message) from rollback_error
        backup_root.rmdir()
        raise
    try:
        shutil.rmtree(backup_root)
    except OSError as error:
        # New output is already installed. Keep and identify any backup left behind.
        print(f"Warning: could not remove old build backup {backup_root}: {error}", file=sys.stderr)


def _stage_bundle(version: str, tag: str, build_dir: Path, dist_dir: Path) -> Path:
    bundle_name = f"matlab-shell-{version}-{tag}"
    work_dir = build_dir / "work"
    stage_dir = build_dir / "stage"

    entry_script = build_dir / "_entry.py"
    entry_script.write_text(
        "from matlab_shell.cli import main\n\nif __name__ == '__main__':\n    main()\n",
        encoding="utf-8",
    )

    spec_path = build_dir / "matlab-shell.spec"
    src_path = (ROOT / "src").as_posix()
    entry_posix = entry_script.as_posix()
    spec_path.write_text(
        f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    [{entry_posix!r}],
    pathex=[{src_path!r}],
    binaries=[],
    datas=[],
    hiddenimports=['matlab_shell.tui', 'matlab_shell.logs', *collect_submodules('pygments.lexers')],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=['matlab'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe_main = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='matlab-shell',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

exe_short = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='msh',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe_main,
    exe_short,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name={bundle_name!r},
)
""",
        encoding="utf-8",
    )

    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--workpath",
            str(work_dir),
            "--distpath",
            str(stage_dir),
            str(spec_path),
        ],
        cwd=ROOT,
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(build_dir / "cache")},
        check=True,
    )

    bundle_dir = stage_dir / bundle_name
    suffix = ".exe" if platform.system() == "Windows" else ""
    for name in ("matlab-shell", "msh"):
        entry = bundle_dir / f"{name}{suffix}"
        if not entry.is_file() or entry.stat().st_size == 0:
            raise ValueError(f"Missing or empty bundle executable: {entry}")
    (bundle_dir / "data").mkdir()
    (bundle_dir / ".matlab-shell-install").write_text(
        f"matlab-shell {version}\n",
        encoding="utf-8",
    )
    if platform.system() == "Windows":
        archive_path = dist_dir / f"{bundle_name}.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(zipfile.ZipInfo("data/"), "")
            for item in sorted(bundle_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=item.relative_to(bundle_dir).as_posix())
    else:
        archive_path = dist_dir / f"{bundle_name}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tf:
            for entry in sorted(bundle_dir.iterdir()):
                tf.add(entry, arcname=entry.name)

    # Keep an unpacked copy beside the archive for local release checks.
    shutil.move(bundle_dir, dist_dir / bundle_name)
    _write_sha256sums(dist_dir, archive_path)
    return archive_path


def build() -> Path:
    version = _read_version()
    tag = _platform_tag()
    dist_dir = ROOT / "dist"
    if os.path.lexists(dist_dir):
        _validate_old_dist(dist_dir)
    with tempfile.TemporaryDirectory(prefix=".dist-stage-", dir=dist_dir.parent) as temp:
        stage = Path(temp)
        pending = stage / "output"
        pending.mkdir()
        archive = _stage_bundle(version, tag, stage, pending)
        _publish_dist(pending, dist_dir)

    result = dist_dir / archive.name
    print(f"Built archive: {result}")
    print(f"Unpacked dir:  {dist_dir / f'matlab-shell-{version}-{tag}'}")
    print(f"Checksums:     {dist_dir / 'SHA256SUMS.txt'}")
    return result

if __name__ == "__main__":
    os.chdir(ROOT)
    build()
