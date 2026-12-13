from pathlib import Path

import pytest

from scripts.extract_release_notes import release_notes


def write_changelogs(directory: Path, chinese: str, english: str) -> None:
    (directory / "CHANGELOG.md").write_text(chinese, encoding="utf-8")
    (directory / "CHANGELOG.en.md").write_text(english, encoding="utf-8")


def test_extract_release_notes_keeps_only_the_exact_version_in_language_order(
    tmp_path: Path,
) -> None:
    write_changelogs(
        tmp_path,
        "# 更新日志\n\n## [Unreleased]\n\n- 未发布\n\n"
        "## [v0.3.10] (2026-12-04)\n\n- 较新版本\n\n"
        "## [v0.3.1] (2026-12-03)\n\n### 修复\n\n- 修复发布流程\n\n"
        "## [v0.3.0] (2026-12-03)\n\n- 旧版本\n",
        "# Changelog\n\n## [v0.3.1] (2026-12-03)\n\n### Fixes\n\n- Fix releases\n",
    )

    assert release_notes("v0.3.1", tmp_path) == (
        "## 简体中文\n\n### 修复\n\n- 修复发布流程\n\n"
        "## English\n\n### Fixes\n\n- Fix releases\n"
    )


@pytest.mark.parametrize(
    "english",
    [
        "## [v0.3.10] (2026-12-04)\n\n- Newer version\n",
        "## [v0.3.1] (2026-12-03)\n\n",
        "## [v0.3.1] (2026-12-03)\n\n- First\n\n"
        "## [v0.3.1] (2026-12-03)\n\n- Duplicate\n",
    ],
    ids=["missing", "empty", "duplicate"],
)
def test_extract_release_notes_rejects_invalid_sections(tmp_path: Path, english: str) -> None:
    write_changelogs(tmp_path, "## [v0.3.1] (2026-12-03)\n\n- 修复发布流程\n", english)

    with pytest.raises(ValueError, match=r"CHANGELOG\.en\.md: .* v0\.3\.1"):
        release_notes("v0.3.1", tmp_path)


def test_repo_changelogs_extract_current_v0_4_0() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    notes = release_notes("v0.4.0", repo_root)
    assert "## 简体中文" in notes
    assert "## English" in notes
    assert "--data-dir" in notes
    assert "ui.appearance" in notes
