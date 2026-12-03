// Tests for editing, deleting, selecting several tasks and drag and drop
// (the parts that do not need the VS Code window).
import * as assert from "node:assert/strict";
import * as fs from "node:fs";
import * as path from "node:path";

import { DonelogCli, type Exec, type ExecOptions, type ExecResult, editArgs } from "../cli";
import { putFirst, withoutIds } from "../grouping";
import {
  ANSWER_PAGE_COMMANDS,
  TASK_PAGE_COMMANDS,
  commandLink,
  escapeHtml,
  renderAnswerPage,
  renderTaskPage,
} from "../html";
import { answerLabels, taskFormLabels, taskLabels } from "../labels";
import { SUMMARY_MAX_LENGTH, TITLE_MAX_LENGTH, formTextOf, parseTaskChanges } from "../newTask";
import { isSelectionArg, taskIdsFrom } from "../prompts";
import { renderTaskForm } from "../taskFormHtml";
import { type GroupNode, type TaskNode, dropStatus, idsToMove } from "../taskTree";
import { type Task, parseDeleteResult, parseStatusResults, parseTask } from "../types";

function rawTask(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 1,
    display_id: "T-0001",
    title: "Login",
    summary: "- added auth",
    status: "todo",
    source: "human",
    agent: null,
    files: [],
    tags: [],
    created_at: "2026-12-02T01:02:03+00:00",
    updated_at: "2026-12-02T01:02:03+00:00",
    completed_at: null,
    ...overrides,
  };
}

function task(overrides: Record<string, unknown> = {}): Task {
  return parseTask(rawTask(overrides));
}

function node(overrides: Record<string, unknown> = {}): TaskNode {
  return { kind: "task", task: task(overrides) };
}

function group(status: GroupNode["status"]): GroupNode {
  return { kind: "group", status, tasks: [] };
}

class FakeExec {
  readonly calls: { args: readonly string[]; options: ExecOptions }[] = [];
  constructor(private readonly data: unknown) {}
  readonly exec: Exec = async (_file, args, options): Promise<ExecResult> => {
    this.calls.push({ args, options });
    return { stdout: `${JSON.stringify({ ok: true, data: this.data })}\n`, stderr: "" };
  };
}

function manifest(): {
  contributes: {
    commands: Array<{ command: string }>;
    keybindings: Array<{ command: string; key: string; when: string; args?: unknown }>;
    menus: Record<string, Array<{ command: string; when?: string; group?: string }>>;
  };
} {
  return JSON.parse(fs.readFileSync(path.resolve(__dirname, "..", "..", "package.json"), "utf8"));
}

suite("editing and deleting through the CLI", () => {
  test("an edit sends the changed fields as --name=value, so a leading - stays text", () => {
    const args = editArgs({
      title: "-weird title",
      status: "done",
      summary: "- first\n- second",
      files: ["src/a.ts"],
      tags: ["auth", "ui"],
    });
    assert.deepEqual(args, [
      "edit",
      "--json",
      "--title=-weird title",
      "--status",
      "done",
      "--summary=- first\n- second",
      "--file=src/a.ts",
      "--tag=auth",
      "--tag=ui",
    ]);
  });

  test("an edit leaves out the fields that did not change", () => {
    assert.deepEqual(editArgs({ status: "in_progress" }), ["edit", "--json", "--status", "in_progress"]);
    assert.deepEqual(editArgs({}), ["edit", "--json"]);
  });

  test("an emptied box clears the summary, files and tags", () => {
    assert.deepEqual(editArgs({ summary: "", files: [], tags: [] }), [
      "edit",
      "--json",
      "--summary=",
      "--no-files",
      "--no-tags",
    ]);
  });

  test("puts the task ID after --", async () => {
    const fake = new FakeExec({ task: rawTask(), changed: true });
    const cli = new DonelogCli("/bin/donelog", "/p", fake.exec);

    const result = await cli.edit(7, { title: "Login" });

    assert.deepEqual(fake.calls[0]?.args, ["edit", "--json", "--title=Login", "--", "7"]);
    assert.equal(result.changed, true);
  });

  test("deletes with --yes, because the editor has already asked", async () => {
    const fake = new FakeExec({ deleted: [rawTask({ id: 2 }), rawTask({ id: 5 })] });

    const deleted = await new DonelogCli("/bin/donelog", "/p", fake.exec).deleteTasks([2, 5]);

    assert.deepEqual(fake.calls[0]?.args, ["delete", "--json", "--yes", "--", "2", "5"]);
    assert.deepEqual(
      deleted.map((item) => item.id),
      [2, 5],
    );
  });

  test("changes several statuses in one run", async () => {
    const fake = new FakeExec({
      task: rawTask({ id: 1, status: "done" }),
      changed: true,
      results: [
        { task: rawTask({ id: 1, status: "done" }), changed: true },
        { task: rawTask({ id: 2, status: "done" }), changed: false },
      ],
    });

    const results = await new DonelogCli("/bin/donelog", "/p", fake.exec).setStatus([1, 2], "done");

    assert.deepEqual(fake.calls[0]?.args, ["status", "--json", "--", "1", "2", "done"]);
    assert.deepEqual(
      results.map((result) => [result.task.id, result.changed]),
      [
        [1, true],
        [2, false],
      ],
    );
  });

  test("reads a status answer from an older CLI as a list of one", () => {
    const results = parseStatusResults({ task: rawTask({ status: "done" }), changed: true });
    assert.equal(results.length, 1);
    assert.equal(results[0]?.task.status, "done");
  });

  test("reads the deleted tasks", () => {
    assert.deepEqual(
      parseDeleteResult({ deleted: [rawTask({ id: 3 })] }).map((item) => item.id),
      [3],
    );
    assert.throws(() => parseDeleteResult({}));
  });
});

suite("showing a change before the reload", () => {
  test("a changed or new task moves to the top, like the CLI's newest-first list", () => {
    const tasks = [task({ id: 1 }), task({ id: 2 }), task({ id: 3 })];
    const updated = task({ id: 3, status: "done" });

    const shown = putFirst(tasks, [updated, task({ id: 9 })]);

    assert.deepEqual(
      shown.map((item) => item.id),
      [3, 9, 1, 2],
    );
    assert.equal(shown[0]?.status, "done");
    assert.equal(tasks[2]?.status, "todo", "the old list is not changed");
  });

  test("deleted tasks disappear", () => {
    const tasks = [task({ id: 1 }), task({ id: 2 }), task({ id: 3 })];
    assert.deepEqual(
      withoutIds(tasks, [1, 3]).map((item) => item.id),
      [2],
    );
  });
});

suite("picking tasks like Windows Explorer", () => {
  const one = node({ id: 1 });
  const two = node({ id: 2 });
  const three = node({ id: 3 });

  test("a menu on a selected task acts on the whole selection", () => {
    assert.deepEqual(taskIdsFrom(two, [one, two, three]), [1, 2, 3]);
  });

  test("a menu on a task outside the selection acts on that task only", () => {
    assert.deepEqual(taskIdsFrom(three, [one, two]), [3]);
  });

  test("status groups in the selection are left out", () => {
    assert.deepEqual(taskIdsFrom(one, [group("todo"), one, two]), [1, 2]);
  });

  test("accepts an ID, text and lists of them, without repeats", () => {
    assert.deepEqual(taskIdsFrom(7), [7]);
    assert.deepEqual(taskIdsFrom("T-0007"), [7]);
    assert.deepEqual(taskIdsFrom([7, "T-0008", 7, "nonsense"]), [7, 8]);
    assert.deepEqual(taskIdsFrom(undefined), []);
  });

  test("only { selection: true } means the shortcut keys", () => {
    assert.ok(isSelectionArg({ selection: true }));
    assert.ok(!isSelectionArg({ selection: "yes" }));
    assert.ok(!isSelectionArg(undefined));
    assert.ok(!isSelectionArg(one));
  });
});

suite("drag and drop between status groups", () => {
  test("dropping on a group or on a task in it gives that status", () => {
    assert.equal(dropStatus(group("done")), "done");
    assert.equal(dropStatus(node({ status: "in_progress" })), "in_progress");
    assert.equal(dropStatus(undefined), undefined);
  });

  test("only tasks that really change move", () => {
    const dragged = [node({ id: 1, status: "todo" }), node({ id: 2, status: "done" }), group("todo"), "junk"];
    assert.deepEqual(idsToMove(dragged, "done"), [1]);
    assert.deepEqual(idsToMove(dragged, "in_progress"), [1, 2]);
  });
});

suite("the edit form", () => {
  test("opens filled in with the task, escaped", () => {
    const labels = { ...taskFormLabels("T-0007"), titleMax: TITLE_MAX_LENGTH };
    const html = renderTaskForm(labels, "n0nce", {
      title: `Fix "quotes" & <tags>`,
      status: "in_progress",
      summary: "\n- starts with an empty line\n</textarea><script>",
      files: ["src/a.ts", "src/b.ts"],
      tags: ["auth", "ui"],
    });

    assert.ok(html.includes('value="Fix &quot;quotes&quot; &amp; &lt;tags&gt;"'));
    assert.ok(html.includes('value="in_progress" checked'));
    assert.ok(!html.includes('value="todo" checked'));
    // One extra line break after <textarea>: the browser drops it, so the text keeps its first empty line.
    assert.ok(html.includes(">\n\n- starts with an empty line\n&lt;/textarea&gt;&lt;script&gt;</textarea>"));
    assert.ok(html.includes(">\nsrc/a.ts\nsrc/b.ts</textarea>"));
    assert.ok(html.includes('value="auth, ui"'));
    assert.ok(html.includes("<details open>"), "files and tags are shown when the task has them");
    assert.equal(html.split("<script").length - 1, 1, "still exactly one script");
  });

  test("an empty form keeps files and tags folded", () => {
    const html = renderTaskForm({ ...taskFormLabels(), titleMax: TITLE_MAX_LENGTH }, "n0nce");
    assert.ok(html.includes("<details>"));
    assert.ok(html.includes('value="todo" checked'));
  });

  const shown = formTextOf({
    title: "Login",
    status: "todo",
    summary: "- line one\n- line two",
    files: ["src/a.ts"],
    tags: ["auth", "a,b"],
  });
  const sent = { type: "submit", ...shown };

  test("saving without changes sends nothing", () => {
    const parsed = parseTaskChanges(sent, shown);
    assert.ok(parsed.ok);
    assert.deepEqual(parsed.changes, {});
  });

  test("only the boxes the person changed are sent", () => {
    const parsed = parseTaskChanges({ ...sent, status: "done", tags: "auth, ui" }, shown);
    assert.ok(parsed.ok);
    assert.deepEqual(parsed.changes, { status: "done", tags: ["auth", "ui"] });
  });

  test("an untouched tag with a comma in it is not split", () => {
    assert.equal(shown.tags, "auth, a,b");
    const parsed = parseTaskChanges({ ...sent, title: "Login page" }, shown);
    assert.ok(parsed.ok);
    assert.equal(parsed.changes.tags, undefined);
  });

  test("Windows line breaks from the browser do not count as a change", () => {
    const parsed = parseTaskChanges({ ...sent, summary: "- line one\r\n- line two" }, shown);
    assert.ok(parsed.ok);
    assert.deepEqual(parsed.changes, {});
  });

  test("long text an AI wrote is checked only when the person changes it", () => {
    const long = formTextOf({ title: "Long", status: "todo", summary: "x".repeat(SUMMARY_MAX_LENGTH + 10), files: [], tags: [] });
    const untouched = parseTaskChanges({ type: "submit", ...long, status: "done" }, long);
    assert.ok(untouched.ok, "changing only the status works");
    assert.deepEqual(untouched.changes, { status: "done" });

    const edited = parseTaskChanges({ type: "submit", ...long, summary: `${long.summary}!` }, long);
    assert.ok(!edited.ok, "a changed summary must fit the limit");
  });

  test("a changed title is checked", () => {
    assert.ok(!parseTaskChanges({ ...sent, title: "   " }, shown).ok);
    assert.ok(!parseTaskChanges({ ...sent, status: "finished" }, shown).ok);
    assert.ok(!parseTaskChanges("junk", shown).ok);
  });

  test("says Save when editing and Add when adding", () => {
    const editing = taskFormLabels("T-0007");
    const adding = taskFormLabels();
    assert.ok(editing.heading.includes("T-0007"));
    assert.notEqual(editing.submit, adding.submit);
    assert.notEqual(editing.shortcut, adding.shortcut);
  });
});

suite("edit and delete in the panel, menus and keys", () => {
  test("the detail panel offers Edit and Delete", () => {
    const html = renderTaskPage(task({ id: 7 }), taskLabels());
    assert.ok(html.includes(escapeHtml(commandLink("donelog.editTask", [7]))));
    assert.ok(html.includes(escapeHtml(commandLink("donelog.deleteTasks", [7]))));
  });

  test("each page may run only the commands of its own buttons", () => {
    const links = (html: string): string[] => [...html.matchAll(/href="command:([\w.]+)\?/g)].map((m) => m[1] ?? "");
    const taskPage = renderTaskPage(task({ id: 7, files: ["a.ts"] }), taskLabels());
    const answerPage = renderAnswerPage(
      "q",
      { verdict: "done", explanation: "", tasks: [task()], droppedIds: [] },
      answerLabels(),
    );
    const allowedOnTask = new Set<string>(TASK_PAGE_COMMANDS);
    const allowedOnAnswer = new Set<string>(ANSWER_PAGE_COMMANDS);
    assert.deepEqual(links(taskPage).filter((command) => !allowedOnTask.has(command)), []);
    assert.deepEqual(links(answerPage).filter((command) => !allowedOnAnswer.has(command)), []);
    assert.ok(!allowedOnAnswer.has("donelog.deleteTasks"), "the AI answer page cannot reach Delete");
  });

  test("the right-click menu of a task has Edit and Delete", () => {
    const menu = manifest().contributes.menus["view/item/context"] ?? [];
    const commands = menu.filter((item) => item.when?.includes("viewItem =~ /^task")).map((item) => item.command);
    assert.ok(commands.includes("donelog.editTask"));
    assert.ok(commands.includes("donelog.deleteTasks"));
    const declared = new Set(manifest().contributes.commands.map((item) => item.command));
    assert.ok(declared.has("donelog.editTask") && declared.has("donelog.deleteTasks"));
    assert.ok(!declared.has("donelog.moveTasks"), "drag and drop's command stays out of the palette");
  });

  test("Delete, F2 and Ctrl+C work only while the task list has focus, on the selection", () => {
    const keys = manifest().contributes.keybindings.filter((item) => item.when.includes("focusedView"));
    assert.deepEqual(
      keys.map((item) => [item.command, item.key]),
      [
        ["donelog.deleteTasks", "delete"],
        ["donelog.editTask", "f2"],
        ["donelog.copyId", "ctrl+c"],
      ],
    );
    for (const item of keys) {
      assert.match(item.when, /focusedView == donelog\.tasks/);
      assert.match(item.when, /!inputFocus/, "typing in the tree's filter box is left alone");
      assert.deepEqual(item.args, { selection: true });
    }
  });

  test("Undo and Redo are in the Command Palette once donelog is ready", () => {
    const palette = manifest().contributes.menus["commandPalette"] ?? [];
    for (const command of ["donelog.undo", "donelog.redo"]) {
      assert.deepEqual(
        palette.find((item) => item.command === command),
        { command, when: "donelog.ready" },
      );
    }
  });
});
