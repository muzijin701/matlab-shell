"""Release collection must reject incomplete, altered, or data-bundling platform assets."""

from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts.verify_release import SUFFIXES, collect, verify_archive_has_no_data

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


def test_verify_archive_has_no_data_checks_zip_and_tar(tmp_path: Path) -> None:
    clean_zip = tmp_path / "matlab-shell-0.4.0-windows-x86_64.zip"
    with zipfile.ZipFile(clean_zip, "w") as zf:
        zf.writestr("msh.exe", b"exe")
        zf.writestr("matlab-shell.exe", b"exe")
    verify_archive_has_no_data(clean_zip)

    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("msh.exe", b"exe")
        zf.writestr(zipfile.ZipInfo("data/"), "")
    with pytest.raises(ValueError, match="must not bundle 'data/'"):
        verify_archive_has_no_data(bad_zip)

    clean_tar = tmp_path / "matlab-shell-0.4.0-linux-x86_64.tar.gz"
    with tarfile.open(clean_tar, "w:gz") as tf:
        info = tarfile.TarInfo("msh")
        info.size = 3
        tf.addfile(info, io.BytesIO(b"bin"))
    verify_archive_has_no_data(clean_tar)

    bad_tar = tmp_path / "bad.tar.gz"
    with tarfile.open(bad_tar, "w:gz") as tf:
        info = tarfile.TarInfo("data/config.json")
        info.size = 2
        tf.addfile(info, io.BytesIO(b"{}"))
    with pytest.raises(ValueError, match="must not bundle 'data/'"):
        verify_archive_has_no_data(bad_tar)
