"""`donelog edit`, `donelog delete` and `donelog status` with several IDs."""

import json
from pathlib import Path
from typing import Any

from conftest import InvokeCli


def _data(output: str) -> Any:
    payload = json.loads(output)
    assert payload["ok"], payload
    return payload["data"]


def _add(cli: InvokeCli, title: str) -> None:
    result = cli("add", title)
    assert result.exit_code == 0, result.output


# --- status with several IDs ---------------------------------------------


def test_status_changes_several_tasks(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "One")
    _add(cli, "Two")

    result = cli("status", "--json", "1", "T-0002", "in_progress")

    data = _data(result.output)
    assert [(r["task"]["display_id"], r["changed"]) for r in data["results"]] == [
        ("T-0001", True),
        ("T-0002", True),
    ]
    assert data["task"]["display_id"] == "T-0001"  # the first one, for older scripts


def test_status_with_one_id_keeps_the_old_json_shape(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "One")

    data = _data(cli("status", "--json", "1", "done").output)

    assert data["task"]["status"] == "done"
    assert data["changed"] is True
    assert len(data["results"]) == 1


def test_status_changes_nothing_when_one_id_is_missing(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "One")

    result = cli("status", "1", "99", "done")

    assert result.exit_code == 1
    assert "T-0099" in result.output
    assert "todo" in cli("show", "1").output


# --- edit -----------------------------------------------------------------


def test_edit_changes_title_summary_files_and_tags(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Login")

    result = cli(
        "edit", "--json", "1", "--title", "Login page", "--summary=- first\n- second",
        "--file=src/a.py", "--tag=auth",
    )  # fmt: skip

    task = _data(result.output)["task"]
    assert task["title"] == "Login page"
    assert task["summary"] == "- first\n- second"
    assert (task["files"], task["tags"]) == (["src/a.py"], ["auth"])
    assert _data(result.output)["changed"] is True


def test_edit_keeps_what_is_not_given_and_can_clear_files_and_tags(
    initialized: Path, cli: InvokeCli
) -> None:
    cli("add", "Login", "-m", "- keep me", "-f", "a.py", "-t", "auth")

    task = _data(cli("edit", "--json", "1", "--no-files", "--no-tags").output)["task"]

    assert task["summary"] == "- keep me"
    assert (task["files"], task["tags"]) == ([], [])


def test_edit_without_options_says_unchanged(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Same")

    result = cli("edit", "1")

    assert result.exit_code == 0
    assert "unchanged" in result.output


def test_edit_refuses_file_together_with_no_files(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Login")

    result = cli("edit", "1", "-f", "a.py", "--no-files")

    assert result.exit_code == 1
    assert "--no-files" in result.output


def test_edit_reports_a_long_title(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Login")

    result = cli("edit", "--json", "1", "--title", "x" * 61)

    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == "invalid"


# --- delete ---------------------------------------------------------------


def test_delete_asks_first_and_keeps_the_task_on_no(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Keep me")

    result = cli("delete", "1", input="n\n")

    assert result.exit_code == 1
    assert "cannot be undone" in result.output
    assert "Keep me" in cli("list").output


def test_delete_with_yes_deletes_several_tasks(initialized: Path, cli: InvokeCli) -> None:
    for title in ("One", "Two", "Three"):
        _add(cli, title)

    result = cli("delete", "--json", "--yes", "1", "3")

    assert [t["display_id"] for t in _data(result.output)["deleted"]] == ["T-0001", "T-0003"]
    listed = cli("list").output
    assert "Two" in listed
    assert "One" not in listed


def test_delete_in_json_mode_needs_yes(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Keep me")

    result = cli("delete", "--json", "1")

    assert json.loads(result.output)["error"]["code"] == "invalid"
    assert "Keep me" in cli("list").output


def test_delete_deletes_nothing_when_one_id_is_missing(initialized: Path, cli: InvokeCli) -> None:
    _add(cli, "Keep me")

    result = cli("delete", "--json", "--yes", "1", "99")

    assert json.loads(result.output)["error"]["code"] == "not_found"
    assert "Keep me" in cli("list").output
