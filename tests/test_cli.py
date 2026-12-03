import json
from pathlib import Path

from conftest import InvokeCli

from donelog import __version__

# --- basics ---------------------------------------------------------------


def test_help_exits_successfully_and_shows_usage(cli: InvokeCli) -> None:
    result = cli("--help")

    assert result.exit_code == 0
    assert "Usage" in result.output


def test_version_option_prints_package_version(cli: InvokeCli) -> None:
    result = cli("--version")

    assert result.exit_code == 0
    assert result.output.strip() == f"donelog {__version__}"


def test_running_without_arguments_shows_help(cli: InvokeCli) -> None:
    result = cli()

    assert "Usage" in result.output


# --- not initialized ------------------------------------------------------


def test_commands_explain_how_to_set_up_when_not_initialized(project: Path, cli: InvokeCli) -> None:
    result = cli("list")

    assert result.exit_code == 1
    assert "donelog init" in result.output
    assert not (project / ".donelog").exists()


def test_commands_find_donelog_in_a_parent_folder(
    initialized: Path, cli: InvokeCli, monkeypatch
) -> None:
    cli("add", "From the root")
    subfolder = initialized / "src" / "deep"
    subfolder.mkdir(parents=True)
    monkeypatch.chdir(subfolder)

    result = cli("list")

    assert result.exit_code == 0
    assert "From the root" in result.output


# --- add / list -----------------------------------------------------------


def test_add_then_list_shows_the_task(initialized: Path, cli: InvokeCli) -> None:
    added = cli("add", "ログイン機能を作った", "-m", "- 認証を追加", "-t", "auth")
    listed = cli("list")

    assert added.exit_code == 0
    assert "T-0001" in added.output
    assert listed.exit_code == 0
    assert "T-0001" in listed.output
    assert "todo" in listed.output
    assert "ログイン機能を作った" in listed.output


def test_list_shows_newest_first_with_one_line_per_task(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "first")
    cli("add", "second")

    lines = cli("list").output.strip().splitlines()

    assert len(lines) == 4  # two tasks, a blank line and the counts
    assert lines[0].startswith("T-0002")
    assert lines[1].startswith("T-0001")
    assert lines[3] == "2 tasks: 0 in_progress, 2 todo, 0 done"


def test_list_counts_all_tasks_even_when_some_are_hidden(initialized: Path, cli: InvokeCli) -> None:
    for number in range(3):
        cli("add", f"task {number}")
    cli("add", "finished", "--status", "done")

    output = cli("list", "--limit", "1").output

    assert "4 tasks: 0 in_progress, 3 todo, 1 done" in output


def test_list_with_a_status_filter_has_no_counts_line(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "open task")

    output = cli("list", "--status", "todo").output

    assert "tasks:" not in output
    assert cli("list", "--status", "done").output.strip() == "No done tasks."


def test_list_filters_by_status(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "open task")
    cli("add", "finished task", "--status", "done")

    result = cli("list", "--status", "done")

    assert "finished task" in result.output
    assert "open task" not in result.output


def test_list_rejects_unknown_status(initialized: Path, cli: InvokeCli) -> None:
    result = cli("list", "--status", "finished")

    assert result.exit_code != 0


def test_list_limit_mentions_hidden_tasks(initialized: Path, cli: InvokeCli) -> None:
    for number in range(3):
        cli("add", f"task {number}")

    result = cli("list", "--limit", "2")

    assert "task 2" in result.output
    assert "task 0" not in result.output
    assert "--limit 0" in result.output


def test_list_with_no_tasks_says_so(initialized: Path, cli: InvokeCli) -> None:
    result = cli("list")

    assert result.exit_code == 0
    assert "No tasks yet." in result.output
    assert 'donelog add "' in result.output


def test_add_rejects_too_long_title(initialized: Path, cli: InvokeCli) -> None:
    result = cli("add", "x" * 61)

    assert result.exit_code == 1
    assert "60 characters" in result.output


# --- search ---------------------------------------------------------------


def test_search_finds_two_character_japanese_word(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "ユーザー認証を追加")
    cli("add", "デザインを調整")

    result = cli("search", "認証")

    assert result.exit_code == 0
    assert "ユーザー認証を追加" in result.output
    assert "デザインを調整" not in result.output


def test_search_accepts_several_words_without_quotes(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "ログイン 認証")
    cli("add", "ログイン 画面")

    result = cli("search", "ログイン", "認証")

    assert "ログイン 認証" in result.output
    assert "ログイン 画面" not in result.output


def test_search_filters_by_status(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "認証 A", "--status", "done")
    cli("add", "認証 B", "--status", "in_progress")

    result = cli("search", "認証", "-s", "in_progress")

    assert "認証 B" in result.output
    assert "認証 A" not in result.output


# --- show / done ----------------------------------------------------------


def test_show_prints_details(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Write docs", "-m", "- wrote README", "-f", "README.md", "-t", "docs")

    result = cli("show", "T-0001")

    assert result.exit_code == 0
    for expected in ["T-0001", "Write docs", "- wrote README", "README.md", "docs", "human"]:
        assert expected in result.output


def test_show_accepts_plain_number(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Write docs")

    assert cli("show", "1").exit_code == 0


def test_show_missing_task_fails(initialized: Path, cli: InvokeCli) -> None:
    result = cli("show", "T-0042")

    assert result.exit_code == 1
    assert "T-0042 was not found" in result.output


def test_show_invalid_id_fails(initialized: Path, cli: InvokeCli) -> None:
    result = cli("show", "abc")

    assert result.exit_code == 1
    assert "not a valid task ID" in result.output


def test_done_marks_task_done(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug", "--status", "in_progress")

    result = cli("done", "T-0001")

    assert result.exit_code == 0
    assert "done" in cli("list").output
    assert "Completed:  -" not in cli("show", "1").output


def test_done_twice_says_already_done(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug")
    cli("done", "1")

    result = cli("done", "1")

    assert result.exit_code == 0
    assert "already done" in result.output


def test_status_moves_a_done_task_back(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug", "--status", "done")

    result = cli("status", "T-0001", "in_progress")

    assert result.exit_code == 0
    assert "in_progress" in result.output
    detail = cli("show", "1").output
    assert "in_progress" in detail
    assert "Completed:  -" in detail


def test_status_to_the_same_status_changes_nothing(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug")

    result = cli("status", "1", "todo")

    assert result.exit_code == 0
    assert "already todo" in result.output


def test_status_rejects_an_unknown_status(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug")

    result = cli("status", "1", "finished")

    assert result.exit_code != 0
    assert "todo" in cli("show", "1").output


# --- export ---------------------------------------------------------------


def test_export_markdown_to_screen(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "認証を追加", "-m", "- JWT")

    result = cli("export")

    assert result.exit_code == 0
    assert "# Task log" in result.output
    assert "## T-0001 認証を追加" in result.output


def test_export_json_to_file(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "認証を追加", "-t", "auth")
    output = initialized / "tasks.json"

    result = cli("export", "--format", "json", "--output", str(output))

    assert result.exit_code == 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["schema_version"] == 2
    assert data["tasks"][0]["title"] == "認証を追加"
    assert data["tasks"][0]["tags"] == ["auth"]
    assert data["tasks"][0]["verified_at"] is None
    assert data["tasks"][0]["check_note"] == ""


def test_show_huge_id_fails_cleanly(initialized: Path, cli: InvokeCli) -> None:
    result = cli("show", "99999999999999999999")

    assert result.exit_code == 1
    assert "too large" in result.output
    assert "Traceback" not in result.output
