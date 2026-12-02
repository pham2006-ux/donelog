from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest

from donelog.ask import (
    ANSWER_SCHEMA,
    MAX_CANDIDATES,
    AskError,
    Verdict,
    ask,
    build_answer,
    build_prompt,
    extract_terms,
    select_candidates,
)
from donelog.models import Source, Status, Task


def make_task(task_id: int, title: str, status: Status = Status.DONE, **extra: Any) -> Task:
    return Task(
        id=task_id,
        title=title,
        summary=extra.get("summary", ""),
        status=status,
        source=Source.AI,
        agent="claude-code",
        files=tuple(extra.get("files", ())),
        tags=tuple(extra.get("tags", ())),
        created_at="2026-12-01T00:00:00+00:00",
        updated_at="2026-12-01T00:00:00+00:00",
        completed_at=None,
    )


@dataclass
class FakeBackend:
    """Stands in for the AI. Returns a fixed answer and remembers what it was sent."""

    reply: Mapping[str, Any]
    calls: list[tuple[str, str, Mapping[str, Any]]] = field(default_factory=list)

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        self.calls.append((system, prompt, schema))
        return self.reply


# --- extract_terms ------------------------------------------------------------


def test_extract_terms_splits_japanese_into_pairs_without_hiragana() -> None:
    terms = extract_terms("ログイン機能って終わった？")

    assert {"ログ", "イン", "機能"} <= terms
    assert "って" not in terms
    assert "った" not in terms


def test_extract_terms_keeps_english_words_and_drops_common_ones() -> None:
    terms = extract_terms("Is the Login feature done?")

    assert {"login", "feature"} <= terms
    assert "the" not in terms
    assert "done" not in terms


def test_extract_terms_keeps_file_names() -> None:
    assert "auth.py" in extract_terms("Did we change auth.py?")


# --- select_candidates ----------------------------------------------------------


def test_select_candidates_returns_everything_when_small() -> None:
    tasks = [make_task(i, f"task {i}") for i in range(5, 0, -1)]

    assert select_candidates(tasks, "anything") == tasks


def test_select_candidates_limits_to_max_and_prefers_matches() -> None:
    noise = [make_task(i, f"Unrelated work {i}") for i in range(500, 0, -1)]
    old_match = make_task(1000, "ログイン画面を作った")
    tasks = [*noise, old_match]  # the match is the oldest one

    result = select_candidates(tasks, "ログインって終わった？")

    assert len(result) == MAX_CANDIDATES
    assert result[0] == old_match
    assert result[1:] == noise[: MAX_CANDIDATES - 1]  # then the newest others


def test_select_candidates_without_terms_takes_newest() -> None:
    tasks = [make_task(i, f"task {i}") for i in range(300, 0, -1)]

    assert select_candidates(tasks, "？？") == tasks[:MAX_CANDIDATES]


# --- build_prompt ---------------------------------------------------------------


def test_prompt_contains_question_tasks_and_rules() -> None:
    tasks = [make_task(3, "ログイン機能を作った", summary="- 認証を追加")]

    prompt = build_prompt("ログイン機能って終わった？", tasks, total=1)

    assert "T-0003" in prompt
    assert "ログイン機能を作った" in prompt
    assert "Question: ログイン機能って終わった？" in prompt
    assert "Use only IDs from the list" in prompt


def test_prompt_says_when_tasks_were_narrowed() -> None:
    prompt = build_prompt("q", [make_task(1, "a")], total=250)

    assert "out of 250" in prompt


# --- build_answer ---------------------------------------------------------------


def test_build_answer_keeps_real_ids_and_drops_made_up_ones() -> None:
    real = make_task(3, "Login")
    answer = build_answer(
        {"verdict": "done", "task_ids": ["T-0003", "T-0999", "nonsense"], "explanation": "ok"},
        [real],
    )

    assert answer.verdict is Verdict.DONE
    assert answer.tasks == (real,)
    assert answer.dropped_ids == ("T-0999", "nonsense")
    assert answer.explanation == "ok"


def test_build_answer_without_real_evidence_becomes_not_recorded() -> None:
    answer = build_answer(
        {"verdict": "done", "task_ids": ["T-0999"], "explanation": "It is done (invented)."},
        [make_task(1, "Other")],
    )

    assert answer.verdict is Verdict.NOT_FOUND
    assert answer.tasks == ()
    assert "invented" not in answer.explanation


def test_build_answer_accepts_number_ids_and_removes_duplicates() -> None:
    task = make_task(2, "Docs")

    answer = build_answer(
        {"verdict": "in_progress", "task_ids": ["2", "T-0002"], "explanation": ""}, [task]
    )

    assert answer.tasks == (task,)


def test_build_answer_rejects_unknown_verdict() -> None:
    with pytest.raises(AskError):
        build_answer({"verdict": "maybe", "task_ids": [], "explanation": ""}, [])


def test_verdict_labels_match_the_four_answers() -> None:
    labels = [verdict.label for verdict in Verdict]

    assert labels == ["Done", "In progress", "Not started", "Not recorded"]


# --- ask --------------------------------------------------------------------------


def test_ask_sends_prompt_and_schema_to_backend() -> None:
    tasks = [make_task(1, "ログイン機能を作った")]
    backend = FakeBackend({"verdict": "done", "task_ids": ["T-0001"], "explanation": "完了"})

    answer = ask("ログイン機能って終わった？", tasks, backend)

    assert answer.verdict is Verdict.DONE
    assert answer.tasks == (tasks[0],)
    ((_, prompt, schema),) = backend.calls
    assert "ログイン機能って終わった？" in prompt
    assert schema == ANSWER_SCHEMA


def test_ask_with_empty_log_does_not_call_the_ai() -> None:
    backend = FakeBackend({"verdict": "done", "task_ids": [], "explanation": ""})

    answer = ask("Is login done?", [], backend)

    assert answer.verdict is Verdict.NOT_FOUND
    assert backend.calls == []


def test_ask_rejects_blank_question() -> None:
    with pytest.raises(AskError):
        ask("   ", [make_task(1, "a")], FakeBackend({}))


def test_ask_passes_at_most_100_tasks_to_the_ai() -> None:
    tasks = [make_task(i, f"task {i}") for i in range(250, 0, -1)]
    backend = FakeBackend({"verdict": "not_found", "task_ids": [], "explanation": ""})

    ask("task", tasks, backend)

    ((_, prompt, _),) = backend.calls
    assert prompt.count('"id": "T-') == MAX_CANDIDATES


def test_build_answer_replaces_made_up_ids_in_the_explanation() -> None:
    real = make_task(3, "Login")

    answer = build_answer(
        {
            "verdict": "done",
            "task_ids": ["T-0003"],
            "explanation": "T-0003で完了。T-0099でも確認。",
        },
        [real],
    )

    assert "T-0003で完了" in answer.explanation
    assert "T-0099" not in answer.explanation
    assert "[unknown task]" in answer.explanation


def test_done_verdict_needs_a_done_task() -> None:
    open_task = make_task(4, "Login", status=Status.IN_PROGRESS)

    answer = build_answer(
        {"verdict": "done", "task_ids": ["T-0004"], "explanation": "It is done."}, [open_task]
    )

    assert answer.verdict is Verdict.IN_PROGRESS
    assert answer.tasks == (open_task,)
    assert answer.explanation == "None of the related tasks is marked done yet."


def test_done_verdict_with_only_todo_evidence_becomes_not_started() -> None:
    answer = build_answer(
        {"verdict": "done", "task_ids": ["T-0005"], "explanation": "x"},
        [make_task(5, "Login", status=Status.TODO)],
    )

    assert answer.verdict is Verdict.TODO
