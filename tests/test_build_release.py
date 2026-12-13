"""Exercise release output replacement only in disposable project directories."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import build_release


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setattr(build_release, "ROOT", tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    old = tmp_path / "dist"
    old.mkdir()
    (old / "old.zip").write_bytes(b"previous archive")
    (old / "SHA256SUMS.txt").write_bytes(b"previous checksum")
    return tmp_path, old


def test_build_replaces_stale_outputs_including_legacy_data_subdir(
    workspace: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, dist = workspace
    legacy_data = dist / "matlab-shell-old" / "data"
    legacy_data.mkdir(parents=True)
    (legacy_data / "history.txt").write_bytes(b"old data")

    def staged(version: str, tag: str, stage: Path, pending: Path) -> Path:
        assert stage.parent == dist.parent
        assert (dist / "old.zip").read_bytes() == b"previous archive"
        archive = pending / f"matlab-shell-{version}-{tag}.zip"
        archive.write_bytes(b"new archive")
        build_release._write_sha256sums(pending, archive)
        return archive

    monkeypatch.setattr(build_release, "_stage_bundle", staged)
    archive = build_release.build()
    assert archive.parent == dist
    assert archive.read_bytes() == b"new archive"
    assert "old.zip" not in (dist / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert not (dist / "old.zip").exists()
    assert not legacy_data.exists()
    assert not list(root.glob(".dist-*"))


def test_build_failure_preserves_prior_output(
    workspace: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, dist = workspace

    def broken(_version: str, _tag: str, _stage: Path, pending: Path) -> Path:
        (pending / "incomplete.zip").write_bytes(b"partial output")
        raise OSError("checksum write failed")

    monkeypatch.setattr(build_release, "_stage_bundle", broken)
    with pytest.raises(OSError, match="checksum write failed"):
        build_release.build()
    assert (dist / "old.zip").read_bytes() == b"previous archive"
    assert (dist / "SHA256SUMS.txt").read_bytes() == b"previous checksum"
    assert not list(root.glob(".dist-*"))


def test_replace_error_restores_prior_output(
    workspace: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, dist = workspace
    staged = root / "staged"
    staged.mkdir()
    real_rename = Path.rename

    def rename(path: Path, target: Path) -> Path:
        if path == staged:
            raise OSError("cannot move into dist")
        return real_rename(path, target)

    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(OSError, match="cannot move into dist"):
        build_release._publish_dist(staged, dist)
    assert (dist / "old.zip").read_bytes() == b"previous archive"
    assert not list(root.glob(".dist-backup-*"))


def test_rollback_error_reports_and_keeps_backup(
    workspace: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, dist = workspace
    staged = root / "staged"
    staged.mkdir()
    real_rename = Path.rename

    def rename(path: Path, target: Path) -> Path:
        if target == dist:
            raise PermissionError("cannot restore dist")
        return real_rename(path, target)

    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(RuntimeError, match="previous output:") as error:
        build_release._publish_dist(staged, dist)
    backup, = root.glob(".dist-backup-*/previous")
    assert str(backup) in str(error.value)
    assert (backup / "old.zip").read_bytes() == b"previous archive"


def test_non_directory_dist_blocks_replace(tmp_path: Path) -> None:
    dist_file = tmp_path / "dist"
    dist_file.write_text("not a dir", encoding="utf-8")
    staged = tmp_path / "staged"
    staged.mkdir()
    with pytest.raises(ValueError, match="real directory"):
        build_release._publish_dist(staged, dist_file)
