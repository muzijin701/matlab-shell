"""Release collection must reject incomplete or altered platform assets."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts.verify_release import SUFFIXES, collect

VERSION = "1.2.3"


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "downloaded"
    for index, suffix in enumerate(SUFFIXES):
        asset_dir = source / f"release-{index}"
        asset_dir.mkdir(parents=True)
        name = f"matlab-shell-{VERSION}-{suffix}"
        payload = suffix.encode()
        (asset_dir / name).write_bytes(payload)
        checksum = hashlib.sha256(payload).hexdigest()
        (asset_dir / "SHA256SUMS.txt").write_text(f"{checksum}  {name}\n", encoding="utf-8")
    return source, tmp_path / "published"


def test_collect_verified_release(files: tuple[Path, Path]) -> None:
    source, destination = files
    collect(VERSION, source, destination)
    lines = (destination / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    for line in lines:
        digest, name = line.split(maxsplit=1)
        assert hashlib.sha256((destination / name).read_bytes()).hexdigest() == digest


def test_collect_rejects_missing_platform(files: tuple[Path, Path]) -> None:
    source, destination = files
    (source / "release-0" / "SHA256SUMS.txt").unlink()
    with pytest.raises(ValueError, match="one checksum manifest"):
        collect(VERSION, source, destination)
    assert not destination.exists()


def test_collect_rejects_tampered_archive(files: tuple[Path, Path]) -> None:
    source, destination = files
    next(source.glob("release-0/*.zip")).write_bytes(b"different")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        collect(VERSION, source, destination)
    assert not destination.exists()


def test_collect_rejects_unlisted_archive(files: tuple[Path, Path]) -> None:
    source, destination = files
    (source / "release-0" / "unlisted.zip").write_bytes(b"extra")
    with pytest.raises(ValueError, match="expected platform set"):
        collect(VERSION, source, destination)
    assert not destination.exists()
