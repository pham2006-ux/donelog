// Tests for Undo and Redo that do not need the VS Code window: the history,
// what `donelog restore` receives, and how the list looks afterwards.
import * as assert from "node:assert/strict";

import { DonelogCli, DonelogError, type Exec, type ExecOptions } from "../cli";
import { HISTORY_LIMIT, type UndoStep, UndoHistory, applyRestore, restoreItems } from "../history";
import { type Task, parseStatusResult, parseTask, taskToJson } from "../types";

function task(id: number, overrides: Partial<Record<string, unknown>> = {}): Task {
  return parseTask({
    id,
    display_id: `T-${String(id).padStart(4, "0")}`,
    title: `Task ${id}`,
    summary: "- did it",
    status: "todo",
    source: "ai",
    agent: null,
    files: ["src/a.ts"],
    tags: ["x"],
    created_at: "2026-12-03T01:00:00+00:00",
    updated_at: "2026-12-03T01:00:00+00:00",
    completed_at: null,
    verified_at: null,
    checked_at: null,
    check_note: "",
    ...overrides,
  });
}

function step(label: string, ...ids: number[]): UndoStep {
  return { label, folder: "/p", changes: ids.map((id) => ({ id, before: null, after: task(id) })) };
}

suite("undo history", () => {
  test("undo takes the newest step, redo the one undone last", () => {
    const history = new UndoHistory();
    const first = step("first", 1);
    const second = step("second", 2);
    history.record(first);
    history.record(second);

    assert.equal(history.next("undo"), second);
    history.moved(second, "undo");
    assert.equal(history.next("undo"), first);
    assert.equal(history.next("redo"), second);
    history.moved(second, "redo");
    assert.equal(history.next("undo"), second);
    assert.equal(history.canRedo, false);
  });

  test("a new step clears what was undone, like in a text editor", () => {
    const history = new UndoHistory();
    const first = step("first", 1);
    history.record(first);
    history.moved(first, "undo");

    history.record(step("new", 2));

    assert.equal(history.canRedo, false);
    assert.equal(history.next("undo")?.label, "new");
  });

  test("keeps only the newest steps", () => {
    const history = new UndoHistory(2);
    history.record(step("a", 1));
    history.record(step("b", 2));
    history.record(step("c", 3));

    history.moved(history.next("undo") as UndoStep, "undo");
    history.moved(history.next("undo") as UndoStep, "undo");

    assert.equal(history.canUndo, false, "step a was dropped");
    assert.equal(HISTORY_LIMIT, 100);
  });

  test("forget drops a step that can no longer be applied; clear drops all", () => {
    const history = new UndoHistory();
    const first = step("first", 1);
    const second = step("second", 2);
    history.record(first);
    history.record(second);

    history.forget(second);
    assert.equal(history.next("undo"), first);

    history.clear();
    assert.equal(history.canUndo, false);
  });

  test("a step without changes is not recorded", () => {
    const history = new UndoHistory();
    history.record({ label: "nothing", folder: "/p", changes: [] });
    assert.equal(history.canUndo, false);
  });

  test("a step undone while the history was cleared is not brought back", () => {
    // For example, the folder changed while `donelog restore` was running.
    const history = new UndoHistory();
    const first = step("first", 1);
    history.record(first);

    history.clear();
    history.moved(first, "undo");

    assert.equal(history.canUndo, false);
    assert.equal(history.canRedo, false);
  });
});

suite("what undo and redo write back", () => {
  const before = task(3, { title: "Old" });
  const after = task(3, { title: "New", updated_at: "2026-12-03T02:00:00+00:00" });
  const edit: UndoStep = { label: "editing T-0003", folder: "/p", changes: [{ id: 3, before, after }] };

  test("undo writes 'before' only if the task still looks like 'after'; redo the reverse", () => {
    assert.deepEqual(restoreItems(edit, "undo"), [{ id: 3, expected: after, task: before }]);
    assert.deepEqual(restoreItems(edit, "redo"), [{ id: 3, expected: before, task: after }]);
  });

  test("after a restore the tasks go back to their old place in the list", () => {
    const newer = task(5, { updated_at: "2026-12-03T01:30:00+00:00" });
    const older = task(1, { updated_at: "2026-12-03T00:00:00+00:00" });
    const list = [after, newer, older];

    const undone = applyRestore(list, restoreItems(edit, "undo"));

    assert.deepEqual(
      undone.map((item) => [item.id, item.title]),
      [
        [5, "Task 5"],
        [3, "Old"],
        [1, "Task 1"],
      ],
    );
  });

  test("a task restored to 'nothing' leaves the list; a deleted one comes back", () => {
    const deleted = task(2);
    const add: UndoStep = { label: "adding T-0002", folder: "/p", changes: [{ id: 2, before: null, after: deleted }] };

    const without = applyRestore([deleted, task(1)], restoreItems(add, "undo"));
    const back = applyRestore(without, restoreItems(add, "redo"));

    assert.deepEqual(without.map((item) => item.id), [1]);
    assert.deepEqual(back.map((item) => item.id), [2, 1], "same time: the higher ID first, like the CLI");
  });
});

suite("restore through the CLI", () => {
  test("a task goes back to the CLI in the JSON shape the CLI printed", () => {
    const raw = { ...taskToJson(task(4, { agent: "claude-code", verified_at: "2026-12-03T03:00:00+00:00" })) };
    assert.deepEqual(taskToJson(parseTask(raw)), raw);
  });

  test("edit and status results carry the task as it was, when the CLI sends it", () => {
    const withBefore = parseStatusResult({ task: taskToJson(task(1)), changed: true, before: taskToJson(task(1)) });
    const older = parseStatusResult({ task: taskToJson(task(1)), changed: true });
    assert.equal(withBefore.before?.id, 1);
    assert.equal(older.before, null);
  });

  test("sends the changes on standard input, not as arguments", async () => {
    const calls: { args: readonly string[]; options: ExecOptions }[] = [];
    const exec: Exec = async (_file, args, options) => {
      calls.push({ args, options });
      return { stdout: `${JSON.stringify({ ok: true, data: { restored: 1 } })}\n`, stderr: "" };
    };
    const restored = task(2, { title: "Back again" });

    const count = await new DonelogCli("/bin/donelog", "/p", exec).restore([
      { id: 2, expected: null, task: restored },
    ]);

    assert.equal(count, 1);
    assert.deepEqual(calls[0]?.args, ["restore", "--json"]);
    assert.deepEqual(JSON.parse(calls[0]?.options.input ?? ""), {
      changes: [{ id: 2, expected: null, task: taskToJson(restored) }],
    });
  });

  test("a conflict from the CLI becomes the 'conflict' error", async () => {
    const exec: Exec = async () => ({
      stdout: JSON.stringify({ ok: false, error: { code: "conflict", message: "Task T-0002 was changed." } }),
      stderr: "",
    });

    await assert.rejects(
      new DonelogCli("/bin/donelog", "/p", exec).restore([{ id: 2, expected: null, task: null }]),
      (error: unknown) => error instanceof DonelogError && error.code === "conflict",
    );
  });
  // The real standard input (UTF-8, Japanese text) is tested with the real CLI
  // in extension.test.ts: here process.execPath is VS Code, not Node.
});
