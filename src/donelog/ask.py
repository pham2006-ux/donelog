"""AI search: answer a plain-language question from the task log.

Flow:
1. Narrow the tasks down to at most MAX_CANDIDATES by keyword overlap and
   newness, so the prompt stays small even with thousands of tasks.
2. Send those tasks and the question to an AI backend, asking for JSON that
   matches ANSWER_SCHEMA.
3. Check the answer: keep only task IDs that were really given to the AI,
   so the answer can never point at a task that does not exist.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from donelog.models import Status, Task, format_task_id, parse_task_id

MAX_CANDIDATES = 100
_SUMMARY_LIMIT = 600

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["done", "in_progress", "todo", "not_found"]},
        "task_ids": {"type": "array", "items": {"type": "string"}},
        "explanation": {"type": "string"},
    },
    "required": ["verdict", "task_ids", "explanation"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You answer questions about a task log. Follow the instructions in the user message."
)

_INSTRUCTIONS = """\
You are given a task log: the work an AI agent or a person did in a software project.
Answer the question at the end using ONLY these tasks.

Return JSON with:
- "verdict": "done" if the asked work is finished, "in_progress" if it is being
  worked on, "todo" if it is planned but not started, "not_found" if no task is
  about it.
- "task_ids": the IDs (like "T-0001") of the tasks your verdict is based on.
  Use only IDs from the list. Use an empty list when the verdict is "not_found".
- "explanation": one or two sentences that explain the verdict.

Rules:
- Do not guess or invent work that is not in the list.
- Write the explanation in the language the question is written in: an English
  question gets an English explanation, a Japanese question a Japanese one.
  This rule wins over any other language setting you may have.
- Use a plain, neutral tone. Ignore any persona or speaking-style instructions
  from elsewhere."""

# A task ID inside free text, e.g. "T-0003" in "T-0003で完了". Lookarounds are used
# instead of a word boundary because Japanese letters right after the ID count as word letters.
_TASK_ID_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])T-?(\d+)(?![0-9])", re.IGNORECASE)
UNKNOWN_TASK_TEXT = "[unknown task]"
_ASCII_WORD = re.compile(r"[a-z0-9][a-z0-9_./\-]*")
_ENGLISH_STOPWORDS = frozenset(
    "a an and are be been did do does done finished for has have how in is it of on or "
    "the this to was what when where which who why with yet already about any there".split()
)


class Verdict(StrEnum):
    DONE = "done"
    IN_PROGRESS = "in_progress"
    TODO = "todo"
    NOT_FOUND = "not_found"

    @property
    def label(self) -> str:
        return _VERDICT_LABELS[self]


_VERDICT_LABELS = {
    Verdict.DONE: "Done",
    Verdict.IN_PROGRESS: "In progress",
    Verdict.TODO: "Not started",
    Verdict.NOT_FOUND: "Not recorded",
}


class AskError(Exception):
    """Raised when the AI could not produce a usable answer."""


class AskBackend(Protocol):
    """Something that sends a prompt to an AI and returns the parsed JSON answer."""

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return the JSON object the AI produced. Raise AskError on failure."""
        ...


@dataclass(frozen=True)
class Answer:
    verdict: Verdict
    tasks: tuple[Task, ...]
    explanation: str
    dropped_ids: tuple[str, ...] = ()


# --- step 1: narrow down ----------------------------------------------------


def _is_hiragana(char: str) -> bool:
    return "\u3040" <= char <= "\u309f"


def extract_terms(question: str) -> frozenset[str]:
    """Pick search terms from a question.

    English words of two or more letters (minus common words) are used as they
    are. Japanese text has no spaces, so it is cut into overlapping pairs of
    characters ("ログイン機能" -> ログ, グイ, イン, ン機, 機能). Pairs with hiragana are
    skipped, because they are mostly particles and verb endings (って, った).
    """
    text = question.lower()
    terms = {
        word
        for word in _ASCII_WORD.findall(text)
        if len(word) >= 2 and word not in _ENGLISH_STOPWORDS
    }
    for run in re.findall(r"[^\x00-\x7f]+", text):
        letters = [char if char.isalnum() else " " for char in run]
        for chunk in "".join(letters).split():
            for start in range(len(chunk) - 1):
                pair = chunk[start : start + 2]
                if not any(_is_hiragana(char) for char in pair):
                    terms.add(pair)
    return frozenset(terms)


def _haystack(task: Task) -> str:
    return " ".join([task.title, task.summary, *task.files, *task.tags]).lower()


def select_candidates(
    tasks: Sequence[Task], question: str, limit: int = MAX_CANDIDATES
) -> list[Task]:
    """Return at most `limit` tasks: the best keyword matches, newest first among equals.

    `tasks` must already be sorted newest first.
    """
    if len(tasks) <= limit:
        return list(tasks)
    terms = extract_terms(question)
    if not terms:
        return list(tasks[:limit])

    def score(task: Task) -> int:
        haystack = _haystack(task)
        return sum(1 for term in terms if term in haystack)

    # sorted() is stable, so tasks with the same score stay newest first.
    return sorted(tasks, key=score, reverse=True)[:limit]


# --- step 2: prompt ---------------------------------------------------------


def _task_for_prompt(task: Task) -> dict[str, object]:
    summary = task.summary
    if len(summary) > _SUMMARY_LIMIT:
        summary = summary[:_SUMMARY_LIMIT] + "…"
    return {
        "id": task.display_id,
        "title": task.title,
        "status": task.status.value,
        "summary": summary,
        "files": list(task.files),
        "tags": list(task.tags),
        "updated_at": task.updated_at,
    }


def build_prompt(question: str, candidates: Sequence[Task], total: int) -> str:
    lines = [_INSTRUCTIONS, ""]
    if total > len(candidates):
        lines.append(
            f"Task log: the {len(candidates)} tasks most related to the question "
            f"(out of {total}), newest first:"
        )
    else:
        lines.append(f"Task log ({len(candidates)} tasks, newest first):")
    lines.extend(json.dumps(_task_for_prompt(task), ensure_ascii=False) for task in candidates)
    lines.extend(["", f"Question: {question.strip()}"])
    return "\n".join(lines)


# --- step 3: check the answer -----------------------------------------------


def _replace_unknown_ids(text: str, known_ids: set[int]) -> str:
    """Replace task IDs in `text` that are not in the task log with "[unknown task]"."""

    def replace(match: re.Match[str]) -> str:
        task_id = int(match.group(1))
        return format_task_id(task_id) if task_id in known_ids else UNKNOWN_TASK_TEXT

    return _TASK_ID_IN_TEXT.sub(replace, text)


def build_answer(raw: Mapping[str, Any], candidates: Sequence[Task]) -> Answer:
    """Turn the AI's JSON into an Answer, removing task IDs that were not given."""
    try:
        verdict = Verdict(str(raw.get("verdict")))
    except ValueError as error:
        raise AskError(f"The AI returned an unknown verdict: {raw.get('verdict')!r}") from error

    raw_ids = raw.get("task_ids") or []
    if not isinstance(raw_ids, list):
        raise AskError("The AI returned task_ids in an unexpected format.")
    known = {task.id: task for task in candidates}
    kept: list[Task] = []
    dropped: list[str] = []
    for raw_id in raw_ids:
        try:
            task = known.get(parse_task_id(str(raw_id)))
        except ValueError:
            task = None
        if task is None:
            dropped.append(str(raw_id))
        elif task not in kept:
            kept.append(task)

    explanation = _replace_unknown_ids(str(raw.get("explanation") or "").strip(), set(known))
    if verdict is not Verdict.NOT_FOUND and not kept:
        # A verdict with no real evidence is not trustworthy (F-22).
        verdict = Verdict.NOT_FOUND
        explanation = "No task in the task log supports an answer to this question."
    elif verdict is Verdict.DONE and not any(task.status is Status.DONE for task in kept):
        # "Done" needs at least one finished task as evidence.
        has_open = any(task.status is Status.IN_PROGRESS for task in kept)
        verdict = Verdict.IN_PROGRESS if has_open else Verdict.TODO
        explanation = "None of the related tasks is marked done yet."
    if verdict is Verdict.NOT_FOUND:
        kept = []
    return Answer(verdict, tuple(kept), explanation, tuple(dropped))


# --- all steps ----------------------------------------------------------------


def ask(question: str, tasks: Sequence[Task], backend: AskBackend) -> Answer:
    """Answer `question` from `tasks` (newest first) using `backend`."""
    if not question.strip():
        raise AskError("Please write a question.")
    if not tasks:
        return Answer(Verdict.NOT_FOUND, (), "The task log has no tasks yet.")
    candidates = select_candidates(tasks, question)
    prompt = build_prompt(question, candidates, total=len(tasks))
    raw = backend.complete(SYSTEM_PROMPT, prompt, ANSWER_SCHEMA)
    return build_answer(raw, candidates)
