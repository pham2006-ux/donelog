import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from donelog.models import Source, Status, format_task_id, parse_task_id
from donelog.store import (
    SCHEMA_VERSION,
    SchemaVersionError,
    TaskNotFoundError,
    TaskStore,
    TaskValidationError,
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "donelog.db"


def make_fake_clock() -> Callable[[], datetime]:
    """Return a clock that moves forward one minute on every call."""
    current = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def tick() -> datetime:
        nonlocal current
        current += timedelta(minutes=1)
        return current

    return tick


@pytest.fixture
def store(db_path: Path) -> Iterator[TaskStore]:
    with TaskStore.open(db_path, clock=make_fake_clock()) as opened:
        yield opened


# --- task IDs -------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [("T-0001", 1), ("t-1", 1), ("T12", 12), ("42", 42), (" T-0100 ", 100)],
)
def test_parse_task_id_accepts_common_forms(text: str, expected: int) -> None:
    assert parse_task_id(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "T-", "T-0000", "0", "-1", "T-1a"])
def test_parse_task_id_rejects_invalid_text(text: str) -> None:
    with pytest.raises(ValueError):
        parse_task_id(text)


def test_format_task_id_pads_to_four_digits() -> None:
    assert format_task_id(7) == "T-0007"
    assert format_task_id(12345) == "T-12345"


# --- schema ---------------------------------------------------------------


def test_new_database_records_schema_version(db_path: Path) -> None:
    TaskStore.open(db_path).close()

    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_database_from_newer_version_is_rejected(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    conn.close()

    with pytest.raises(SchemaVersionError):
        TaskStore.open(db_path)


# --- add / get ------------------------------------------------------------


def test_add_returns_task_with_defaults(store: TaskStore) -> None:
    task = store.add(title="Set up the project", summary="- created pyproject.toml")

    assert task.id == 1
    assert task.display_id == "T-0001"
    assert task.status is Status.TODO
    assert task.source is Source.HUMAN
    assert task.agent is None
    assert task.files == ()
    assert task.tags == ()
    assert task.created_at == task.updated_at
    assert task.completed_at is None


def test_add_stores_all_fields_and_get_reads_them_back(store: TaskStore) -> None:
    added = store.add(
        title="ログイン機能を作った",
        summary="- 認証APIを追加\n- テストを追加",
        status=Status.DONE,
        source=Source.AI,
        agent="claude-code",
        files=["src\\auth\\login.py", "tests/test_login.py"],
        tags=["auth", "認証"],
    )

    fetched = store.get(added.id)

    assert fetched == added
    assert fetched.files == ("src/auth/login.py", "tests/test_login.py")
    assert fetched.tags == ("auth", "認証")
    assert fetched.completed_at is not None


def test_add_cleans_up_files_and_tags(store: TaskStore) -> None:
    task = store.add(title="t", summary="s", files=[" a.py ", "", "a.py"], tags=["ui", " ui ", ""])

    assert task.files == ("a.py",)
    assert task.tags == ("ui",)


def test_add_assigns_increasing_ids(store: TaskStore) -> None:
    first = store.add(title="first", summary="")
    second = store.add(title="second", summary="")

    assert second.id == first.id + 1


@pytest.mark.parametrize("title", ["", "   ", "x" * 61])
def test_add_rejects_invalid_title(store: TaskStore, title: str) -> None:
    with pytest.raises(TaskValidationError):
        store.add(title=title, summary="")


def test_add_accepts_title_of_exactly_sixty_characters(store: TaskStore) -> None:
    task = store.add(title="あ" * 60, summary="")

    assert len(task.title) == 60


def test_get_missing_task_raises(store: TaskStore) -> None:
    with pytest.raises(TaskNotFoundError):
        store.get(999)


# --- update ---------------------------------------------------------------


def test_update_status_to_done_sets_completed_at(store: TaskStore) -> None:
    task = store.add(title="t", summary="s", status=Status.IN_PROGRESS)

    updated = store.update(task.id, status=Status.DONE)

    assert updated.status is Status.DONE
    assert updated.completed_at == updated.updated_at
    assert updated.updated_at > task.updated_at


def test_update_away_from_done_clears_completed_at(store: TaskStore) -> None:
    task = store.add(title="t", summary="s", status=Status.DONE)

    reopened = store.update(task.id, status=Status.IN_PROGRESS)

    assert reopened.completed_at is None


def test_update_summary_keeps_status(store: TaskStore) -> None:
    task = store.add(title="t", summary="old", status=Status.IN_PROGRESS)

    updated = store.update(task.id, summary="new")

    assert updated.summary == "new"
    assert updated.status is Status.IN_PROGRESS


def test_update_does_not_change_the_original_object(store: TaskStore) -> None:
    task = store.add(title="t", summary="old")

    store.update(task.id, summary="new")

    assert task.summary == "old"


def test_update_missing_task_raises(store: TaskStore) -> None:
    with pytest.raises(TaskNotFoundError):
        store.update(999, status=Status.DONE)


# --- list / count ---------------------------------------------------------


def test_list_returns_newest_first(store: TaskStore) -> None:
    first = store.add(title="first", summary="")
    second = store.add(title="second", summary="")
    store.update(first.id, summary="touched later")

    assert [task.id for task in store.list_tasks()] == [first.id, second.id]


def test_list_filters_by_status_and_limits(store: TaskStore) -> None:
    store.add(title="a", summary="", status=Status.DONE)
    store.add(title="b", summary="", status=Status.TODO)
    store.add(title="c", summary="", status=Status.DONE)

    assert [t.title for t in store.list_tasks(status=Status.DONE)] == ["c", "a"]
    assert len(store.list_tasks(limit=2)) == 2
    assert store.count() == 3
    assert store.count(status=Status.TODO) == 1


# --- search ---------------------------------------------------------------


def test_search_finds_two_character_japanese_word(store: TaskStore) -> None:
    store.add(title="ログイン画面の認証を追加", summary="- JWTを使った")
    store.add(title="トップページのデザイン", summary="- 色を変えた")

    results = store.search("認証")

    assert [t.title for t in results] == ["ログイン画面の認証を追加"]


@pytest.mark.parametrize(
    ("query", "expected_title"),
    [
        ("login", "Login form"),  # title
        ("password", "Login form"),  # summary
        ("auth.py", "Login form"),  # file name
        ("security", "Login form"),  # tag
    ],
)
def test_search_looks_in_title_summary_files_and_tags(
    store: TaskStore, query: str, expected_title: str
) -> None:
    store.add(
        title="Login form",
        summary="- check the password",
        files=["src/auth.py"],
        tags=["security"],
    )
    store.add(title="Unrelated", summary="- nothing here")

    assert [t.title for t in store.search(query)] == [expected_title]


def test_search_is_case_insensitive_for_ascii(store: TaskStore) -> None:
    store.add(title="Add README", summary="")

    assert len(store.search("readme")) == 1


def test_search_requires_every_keyword(store: TaskStore) -> None:
    store.add(title="ログイン 認証", summary="")
    store.add(title="ログイン 画面", summary="")

    assert [t.title for t in store.search("ログイン 認証")] == ["ログイン 認証"]


def test_search_treats_wildcard_characters_literally(store: TaskStore) -> None:
    store.add(title="100% done", summary="")
    store.add(title="1000 rows", summary="")
    store.add(title="snake_case", summary="")
    store.add(title="snakeXcase", summary="")

    assert [t.title for t in store.search("100%")] == ["100% done"]
    assert [t.title for t in store.search("snake_case")] == ["snake_case"]


def test_search_filters_by_status(store: TaskStore) -> None:
    store.add(title="認証 その1", summary="", status=Status.DONE)
    store.add(title="認証 その2", summary="", status=Status.TODO)

    assert [t.title for t in store.search("認証", status=Status.TODO)] == ["認証 その2"]


def test_search_with_blank_query_returns_everything(store: TaskStore) -> None:
    store.add(title="a", summary="")
    store.add(title="b", summary="")

    assert len(store.search("   ")) == 2


def test_search_ten_thousand_tasks_within_one_second(store: TaskStore) -> None:
    store.add_many(
        [
            {"title": f"Task number {i}", "summary": f"- did step {i}\n- wrote tests"}
            for i in range(10_000)
        ]
    )
    store.add(title="ユーザー認証を追加", summary="- ログイン")

    started = time.perf_counter()
    results = store.search("認証")
    elapsed = time.perf_counter() - started

    assert len(results) == 1
    assert elapsed < 1.0


# --- all ------------------------------------------------------------------


def test_all_tasks_returns_tasks_in_id_order(store: TaskStore) -> None:
    store.add(title="a", summary="")
    store.add(title="b", summary="")
    store.update(1, summary="newer")

    assert [t.title for t in store.all_tasks()] == ["a", "b"]


def test_parse_task_id_rejects_numbers_too_large_for_sqlite() -> None:
    with pytest.raises(ValueError, match="too large"):
        parse_task_id("99999999999999999999")


def test_title_line_breaks_become_spaces(store: TaskStore) -> None:
    task = store.add(title="first line\nsecond\tline", summary="")

    assert task.title == "first line second line"


def test_ai_tasks_need_a_summary(store: TaskStore) -> None:
    with pytest.raises(TaskValidationError, match="Summary"):
        store.add(title="t", summary="  ", source=Source.AI)


def test_human_tasks_may_skip_the_summary(store: TaskStore) -> None:
    assert store.add(title="t", summary="", source=Source.HUMAN).summary == ""


def test_update_rejects_empty_summary(store: TaskStore) -> None:
    task = store.add(title="t", summary="- s")

    with pytest.raises(TaskValidationError):
        store.update(task.id, summary="   ")


def test_search_finds_files_with_windows_separators(store: TaskStore) -> None:
    store.add(title="t", summary="", files=[r"src\donelog\store.py"])

    assert len(store.search(r"src\donelog\store.py")) == 1
    assert len(store.search("src/donelog/store.py")) == 1
