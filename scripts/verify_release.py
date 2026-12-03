"""Verify exact release assets and run an offline installer smoke test."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

SUFFIXES = ("windows-x86_64.zip", "macos-arm64.tar.gz", "linux-x86_64.tar.gz")


def collect(version: str, artifacts: Path, destination: Path) -> None:
    expected = {f"matlab-shell-{version}-{suffix}" for suffix in SUFFIXES}
    sources: dict[str, Path] = {}
    hashes: dict[str, str] = {}
    manifests = list(artifacts.rglob("SHA256SUMS.txt"))
    if len(manifests) != len(expected):
        raise ValueError("Expected exactly one checksum manifest per platform job")
    for manifest in manifests:
        entries = manifest.read_text(encoding="utf-8").splitlines()
        if len(entries) != 1:
            raise ValueError(f"Expected one checksum in {manifest}")
        checksum, name = entries[0].split(maxsplit=1)
        if name not in expected or name in sources:
            raise ValueError(f"Unexpected or duplicate release asset: {name}")
        src = manifest.parent / name
        with src.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if checksum != digest:
            raise ValueError(f"SHA-256 mismatch: {name}")
        sources[name] = src
        hashes[name] = digest

    archives = {
        path
        for path in artifacts.rglob("*")
        if path.is_file() and path.name.endswith((".zip", ".tar.gz"))
    }
    if set(sources) != expected or set(sources.values()) != archives:
        raise ValueError("Artifact directory does not match the expected platform set")

    destination.mkdir()
    for name, src in sorted(sources.items()):
        shutil.copyfile(src, destination / name)
    (destination / "SHA256SUMS.txt").write_text(
        "".join(f"{hashes[name]}  {name}\n" for name in sorted(hashes)),
        encoding="utf-8",
    )


def smoke(archive: Path, version: str) -> None:
    checkout = Path(__file__).resolve().parents[1]
    windows = os.name == "nt"
    suffix = ".exe" if windows else ""
    with tempfile.TemporaryDirectory(prefix="msh-release-test-") as fixture:
        root = Path(fixture)
        home = root / "home"
        install = home / "program"
        installed_data = home / ".matlab-shell"
        bin_dir = home / "bin"
        installed_data.mkdir(parents=True)
        history = installed_data / "history.txt"
        history.write_bytes(b"test marker\n")
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "roaming"),
            "LOCALAPPDATA": str(home / "local"),
            "MATLAB_SHELL_INSTALL_DIR": str(install),
            "MATLAB_SHELL_BIN_DIR": str(bin_dir),
            "MATLAB_SHELL_ARCHIVE": str(archive.resolve(strict=True)),
            "MATLAB_SHELL_NO_MODIFY_PATH": "1",
        }
        installer = (
            ["pwsh", "-NoProfile", "-File", str(checkout / "install.ps1")]
            if windows
            else ["sh", str(checkout / "install.sh")]
        )
        marker = install / ".matlab-shell-install"
        for pass_number in range(2):
            if pass_number == 1:
                marker.write_bytes(b"old program marker\n")
            subprocess.run(installer, env=env, cwd=root, check=True)
            if marker.read_text(encoding="utf-8") != f"matlab-shell {version}\n":
                raise ValueError("Install did not replace the old program")
            if (install / "data").exists() or history.read_bytes() != b"test marker\n":
                raise ValueError("Install changed the disposable user data or kept portable data")
            entry_dir = install if windows else bin_dir
            for entry in ("msh", "matlab-shell"):
                args = [str(entry_dir / f"{entry}{suffix}"), "--version"]
                result = subprocess.run(
                    args, env=env, cwd=root, check=True, capture_output=True, text=True
                )
                if not result.stdout.strip().endswith(f" {version}"):
                    raise ValueError(f"Unexpected {entry} version: {result.stdout!r}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    smoke_parser = modes.add_parser("smoke")
    smoke_parser.add_argument("archive", type=Path)
    smoke_parser.add_argument("version")
    collect_parser = modes.add_parser("collect")
    collect_parser.add_argument("version")
    collect_parser.add_argument("artifacts", type=Path)
    collect_parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.mode == "smoke":
        smoke(args.archive, args.version)
    else:
        collect(args.version, args.artifacts, args.destination)
