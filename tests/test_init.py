from pathlib import Path

from conftest import InvokeCli

from donelog.project import CLAUDE_MD_END, CLAUDE_MD_START, add_to_gitignore


def test_init_creates_folder_database_and_gitignore(project: Path, cli: InvokeCli) -> None:
    result = cli("init", "--yes")

    assert result.exit_code == 0, result.output
    assert (project / ".donelog" / "donelog.db").is_file()
    assert ".donelog/" in (project / ".gitignore").read_text(encoding="utf-8")


def test_init_shows_mcp_registration_command(project: Path, cli: InvokeCli) -> None:
    result = cli("init", "--yes")

    assert "claude mcp add --scope local donelog --" in result.output
    assert "mcp" in result.output


def test_init_creates_claude_md_when_missing(project: Path, cli: InvokeCli) -> None:
    cli("init", "--yes")

    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert CLAUDE_MD_START in text
    assert "add_task" in text
    assert CLAUDE_MD_END in text


def test_init_keeps_existing_claude_md_content(project: Path, cli: InvokeCli) -> None:
    (project / "CLAUDE.md").write_text("# My rules\n\n- be kind\n", encoding="utf-8")

    cli("init", "--yes")

    text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.startswith("# My rules\n\n- be kind\n")
    assert CLAUDE_MD_START in text


def test_init_asks_before_changing_claude_md(project: Path, cli: InvokeCli) -> None:
    (project / "CLAUDE.md").write_text("# My rules\n", encoding="utf-8")

    result = cli("init", input="n\n")

    assert result.exit_code == 0
    assert "Add them to CLAUDE.md?" in result.output
    assert (project / "CLAUDE.md").read_text(encoding="utf-8") == "# My rules\n"


def test_init_adds_instructions_when_user_says_yes(project: Path, cli: InvokeCli) -> None:
    result = cli("init", input="y\n")

    assert result.exit_code == 0
    assert CLAUDE_MD_START in (project / "CLAUDE.md").read_text(encoding="utf-8")


def test_init_twice_does_not_duplicate_anything(project: Path, cli: InvokeCli) -> None:
    cli("init", "--yes")
    cli("add", "keep me")

    result = cli("init", "--yes")

    assert result.exit_code == 0
    assert "already" in result.output
    claude_md = (project / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude_md.count(CLAUDE_MD_START) == 1
    gitignore = (project / ".gitignore").read_text(encoding="utf-8")
    assert gitignore.count(".donelog/") == 1
    assert "keep me" in cli("list").output


def test_init_keeps_windows_line_endings_in_claude_md(project: Path, cli: InvokeCli) -> None:
    (project / "CLAUDE.md").write_bytes(b"# Rules\r\n- one\r\n")

    cli("init", "--yes")

    data = (project / "CLAUDE.md").read_bytes()
    assert data.startswith(b"# Rules\r\n- one\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")


def test_gitignore_entry_is_appended_after_existing_lines(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("node_modules/", encoding="utf-8")

    assert add_to_gitignore(tmp_path) is True

    lines = (tmp_path / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "node_modules/"
    assert lines[-1] == ".donelog/"


def test_gitignore_recognizes_existing_entry_variants(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("/.donelog\n", encoding="utf-8")

    assert add_to_gitignore(tmp_path) is False


def test_init_handles_claude_md_that_is_not_utf8(project: Path, cli: InvokeCli) -> None:
    original = "# ルール\n".encode("cp932")
    (project / "CLAUDE.md").write_bytes(original)

    result = cli("init", "--yes")

    assert result.exit_code == 0, result.output
    assert (project / "CLAUDE.md").read_bytes().startswith(original)
