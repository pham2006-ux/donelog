// Tests for the parts that do not need the VS Code window.
import * as assert from "node:assert/strict";
import * as fs from "node:fs";
import * as path from "node:path";

import { ASK_TIMEOUT_MS, DonelogCli, DonelogError, type Exec, type ExecOptions, type ExecResult, nodeExec } from "../cli";
import { askProgressMessage, formatTaskId, taskIdFrom, validateTitle } from "../commands";
import { type SearchEnvironment, findCommand, isInside, resolveDonelog } from "../executable";
import { findProjectRoot, resolveTaskFile } from "../files";
import { groupByStatus, openTasks, splitKeywords } from "../grouping";
import {
  PANEL_COMMANDS,
  commandLink,
  escapeHtml,
  formatLocalTime,
  type DoctorPage,
  renderAnswerPage,
  renderDoctorPage,
  renderTaskPage,
  showTaskLink,
  withCode,
} from "../html";
import { checkFix, doctorPage, taskFormLabels } from "../labels";
import { MAX_TAGS, SUMMARY_MAX_LENGTH, TITLE_MAX_LENGTH, parseNewTask } from "../newTask";
import { renderTaskForm } from "../taskFormHtml";
import { taskDescription } from "../taskTree";
import { OutputShapeError, type Task, parseDoctorResult, parseTask, parseTaskList } from "../types";

function rawTask(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 1,
    display_id: "T-0001",
    title: "Login",
    summary: "- added auth",
    status: "done",
    source: "ai",
    agent: "claude-code",
    files: ["src/auth.py"],
    tags: ["auth"],
    created_at: "2026-12-02T01:02:03+00:00",
    updated_at: "2026-12-02T01:02:03+00:00",
    completed_at: "2026-12-02T01:02:03+00:00",
    ...overrides,
  };
}

function task(overrides: Record<string, unknown> = {}): Task {
  return parseTask(rawTask(overrides));
}

const TASK_LABELS = {
  status: { todo: "Not started", in_progress: "In progress", done: "Done" },
  source: "Recorded by",
  created: "Created",
  updated: "Updated",
  completed: "Completed",
  summary: "Summary",
  noSummary: "No summary.",
  files: "Files",
  tags: "Tags",
  aiCheck: "AI check",
  verified: "Verified",
  notChecked: "Not checked yet",
  checkNote: "Check note",
  markDone: "Mark as Done",
  changeStatus: "Change Status...",
  copyId: "Copy ID",
  edit: "Edit",
  delete: "Delete",
  openFile: "Open this file",
} as const;

const ANSWER_LABELS = {
  question: "Question",
  verdict: { todo: "Not started", in_progress: "In progress", done: "Done", not_found: "Not recorded" },
  evidence: "Evidence",
  noEvidence: "None",
  droppedNote: (count: number) => `Removed ${count}`,
} as const;

// --- types ---------------------------------------------------------------------

suite("parsing the CLI's JSON", () => {
  test("reads a task and renames fields", () => {
    const parsed = task();
    assert.equal(parsed.displayId, "T-0001");
    assert.deepEqual(parsed.files, ["src/auth.py"]);
    assert.equal(parsed.completedAt, "2026-12-02T01:02:03+00:00");
  });

  test("accepts a missing agent and completion time", () => {
    const parsed = task({ agent: null, completed_at: null });
    assert.equal(parsed.agent, null);
    assert.equal(parsed.completedAt, null);
  });

  test("reads the AI check, and works with an older CLI that has none", () => {
    const checked = task({
      verified_at: "2026-12-03T00:00:00+00:00",
      checked_at: "2026-12-03T00:00:00+00:00",
      check_note: "Tests pass.",
    });
    assert.equal(checked.verifiedAt, "2026-12-03T00:00:00+00:00");
    assert.equal(checked.checkNote, "Tests pass.");

    const older = task();
    assert.equal(older.verifiedAt, null);
    assert.equal(older.checkedAt, null);
    assert.equal(older.checkNote, "");
  });

  test("rejects unknown statuses and wrong types", () => {
    assert.throws(() => parseTask(rawTask({ status: "maybe" })), OutputShapeError);
    assert.throws(() => parseTask(rawTask({ id: "1" })), OutputShapeError);
    assert.throws(() => parseTask(rawTask({ files: [1] })), OutputShapeError);
    assert.throws(() => parseTask(null), OutputShapeError);
  });

  test("reads a task list", () => {
    const list = parseTaskList({ count: 1, truncated: false, tasks: [rawTask()] });
    assert.equal(list.tasks.length, 1);
    assert.equal(list.truncated, false);
  });
});

// --- cli -----------------------------------------------------------------------

class FakeExec {
  readonly calls: { file: string; args: readonly string[]; options: ExecOptions }[] = [];
  constructor(private readonly result: ExecResult) {}
  readonly exec: Exec = async (file, args, options) => {
    this.calls.push({ file, args, options });
    return this.result;
  };
}

function okOutput(data: unknown): ExecResult {
  return { stdout: `${JSON.stringify({ ok: true, data })}\n`, stderr: "" };
}

suite("running the CLI", () => {
  test("lists tasks with --json in the project folder", async () => {
    const fake = new FakeExec(okOutput({ count: 1, truncated: false, tasks: [rawTask()] }));
    const cli = new DonelogCli("/bin/donelog", "/project", fake.exec);

    const list = await cli.list();

    assert.equal(list.tasks[0]?.title, "Login");
    assert.deepEqual(fake.calls[0]?.args, ["list", "--limit", "0", "--json"]);
    assert.equal(fake.calls[0]?.options.cwd, "/project");
  });

  test("puts user text after -- so it is never read as an option", async () => {
    const fake = new FakeExec(okOutput(rawTask({ status: "todo" })));
    const cli = new DonelogCli("/bin/donelog", "/project", fake.exec);

    await cli.add({ title: "--help me", status: "todo", summary: "", files: [], tags: [] });

    assert.deepEqual(fake.calls[0]?.args, ["add", "--status", "todo", "--json", "--", "--help me"]);
  });

  test("passes the details, files and tags as --name=value, so a leading - stays text", async () => {
    const fake = new FakeExec(okOutput(rawTask({ status: "in_progress" })));
    const cli = new DonelogCli("/bin/donelog", "/project", fake.exec);

    await cli.add({
      title: "Login",
      status: "in_progress",
      summary: "- Added the form\n- Checked it",
      files: ["src/login.ts", "-weird.ts"],
      tags: ["auth"],
    });

    assert.deepEqual(fake.calls[0]?.args, [
      "add",
      "--status",
      "in_progress",
      "--json",
      "--summary=- Added the form\n- Checked it",
      "--file=src/login.ts",
      "--file=-weird.ts",
      "--tag=auth",
      "--",
      "Login",
    ]);
  });

  test("changes a status with the ID and status after --", async () => {
    const fake = new FakeExec(okOutput({ task: rawTask({ status: "in_progress" }), changed: true }));

    const [result] = await new DonelogCli("/bin/donelog", "/p", fake.exec).setStatus([7], "in_progress");

    assert.deepEqual(fake.calls[0]?.args, ["status", "--json", "--", "7", "in_progress"]);
    assert.equal(result?.changed, true);
    assert.equal(result?.task.status, "in_progress");
  });

  test("rejects a status result without the changed flag", async () => {
    const fake = new FakeExec(okOutput({ task: rawTask() }));
    await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).setStatus([1], "done"), {
      code: "bad_output",
    });
  });

  test("gives the AI more time", async () => {
    const fake = new FakeExec(okOutput({ verdict: "not_found", explanation: "", tasks: [], dropped_ids: [] }));
    await new DonelogCli("/bin/donelog", "/p", fake.exec).ask("done?");
    assert.equal(fake.calls[0]?.options.timeoutMs, ASK_TIMEOUT_MS);
    assert.deepEqual(fake.calls[0]?.args, ["ask", "--json", "--", "done?"]);
  });

  test("passes the init options as flags", async () => {
    const fake = new FakeExec(okOutput({ root: "/p", register_command: "claude mcp add", claude: null }));
    await new DonelogCli("/bin/donelog", "/p", fake.exec).init({ addClaudeMd: true, connectClaude: true });
    assert.deepEqual(fake.calls[0]?.args, ["init", "--json", "--yes", "--connect-claude"]);
  });

  test("turns a CLI error into a DonelogError with its code", async () => {
    const fake = new FakeExec({
      stdout: JSON.stringify({ ok: false, error: { code: "not_initialized", message: "run init" } }),
      stderr: "",
    });
    await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).list(), (error: unknown) => {
      assert.ok(error instanceof DonelogError);
      assert.equal(error.code, "not_initialized");
      assert.equal(error.message, "run init");
      return true;
    });
  });

  test("treats unknown error codes as failed", async () => {
    const fake = new FakeExec({ stdout: JSON.stringify({ ok: false, error: { code: "new" } }), stderr: "" });
    await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).list(), { code: "failed" });
  });

  test("reports output that is not JSON, with the error text", async () => {
    const fake = new FakeExec({ stdout: "", stderr: "Error: No such option: --json" });
    await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).list(), (error: unknown) => {
      assert.ok(error instanceof DonelogError);
      assert.equal(error.code, "bad_output");
      assert.match(error.message, /No such option/);
      return true;
    });
  });

  test("reports JSON of the wrong shape", async () => {
    const fake = new FakeExec(okOutput({ tasks: "nope" }));
    await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).list(), { code: "bad_output" });
  });

  test("maps run failures to codes", async () => {
    const cases: [ExecResult["failure"], string][] = [
      ["notFound", "cli_missing"],
      ["timeout", "timeout"],
      ["cancelled", "cancelled"],
      ["startFailed", "failed"],
    ];
    for (const [failure, code] of cases) {
      const fake = new FakeExec({ stdout: "", stderr: "", ...(failure ? { failure } : {}) });
      await assert.rejects(new DonelogCli("/bin/donelog", "/p", fake.exec).list(), { code });
    }
  });

  test("nodeExec reports a program that does not exist", async () => {
    const missing = path.join(path.parse(process.cwd()).root, "no-such-folder", "donelog-missing");
    const result = await nodeExec(missing, [], { cwd: process.cwd(), timeoutMs: 5000 });
    assert.equal(result.failure, "notFound");
  });
});

// --- executable ------------------------------------------------------------------

function environment(
  platform: NodeJS.Platform,
  pathVariable: string,
  files: readonly string[],
  excludedFolders: readonly string[] = [],
): SearchEnvironment {
  return {
    platform,
    pathVariable,
    homeDir: platform === "win32" ? "C:\\Users\\me" : "/home/me",
    excludedFolders,
    isExecutableFile: (file) => files.includes(file),
  };
}

suite("finding the donelog command", () => {
  test("searches absolute PATH entries and skips relative ones", () => {
    const env = environment("linux", ".:bin:/usr/local/bin", ["bin/donelog", "/usr/local/bin/donelog"]);
    assert.equal(findCommand("donelog", env), "/usr/local/bin/donelog");
  });

  test("on Windows, only .exe files count and quotes are removed", () => {
    const env = environment("win32", '"C:\\Tools";C:\\npm', ["C:\\npm\\donelog.cmd", "C:\\Tools\\donelog.exe"]);
    assert.equal(findCommand("donelog", env), "C:\\Tools\\donelog.exe");
  });

  test("skips PATH entries inside the open folder", () => {
    const env = environment(
      "win32",
      "C:\\Repo\\bin;C:\\Tools",
      ["C:\\Repo\\bin\\donelog.exe", "C:\\Tools\\donelog.exe"],
      ["c:\\repo"],
    );
    assert.equal(findCommand("donelog", env), "C:\\Tools\\donelog.exe");
    assert.ok(isInside("/home/me/repo/bin", "/home/me/repo", "linux"));
    assert.ok(isInside("/home/me/repo", "/home/me/repo", "linux"));
    assert.ok(!isInside("/home/me/repo-other", "/home/me/repo", "linux"));
  });

  test("falls back to ~/.local/bin", () => {
    const env = environment("win32", "", ["C:\\Users\\me\\.local\\bin\\donelog.exe"]);
    assert.deepEqual(resolveDonelog("", env), { kind: "found", path: "C:\\Users\\me\\.local\\bin\\donelog.exe" });
  });

  test("reports a missing command", () => {
    assert.deepEqual(resolveDonelog("", environment("linux", "/usr/bin", [])), { kind: "missing" });
  });

  test("checks the setting", () => {
    const env = environment("win32", "", ["C:\\tools\\donelog.exe"]);
    assert.deepEqual(resolveDonelog("donelog.exe", env), { kind: "invalidSetting", reason: "notAbsolute" });
    assert.deepEqual(resolveDonelog("C:\\tools\\donelog.cmd", env), { kind: "invalidSetting", reason: "notExe" });
    assert.deepEqual(resolveDonelog("C:\\tools\\donelog.ps1", env), { kind: "invalidSetting", reason: "notExe" });
    assert.deepEqual(resolveDonelog("C:\\other\\donelog.exe", env), { kind: "invalidSetting", reason: "notFound" });
    assert.deepEqual(resolveDonelog(" C:\\tools\\donelog.exe ", env), { kind: "found", path: "C:\\tools\\donelog.exe" });
  });
});

// --- grouping and input --------------------------------------------------------------

suite("grouping and input", () => {
  test("groups tasks: in progress, not started, done", () => {
    const groups = groupByStatus([task({ id: 1 }), task({ id: 2, status: "todo" }), task({ id: 3, status: "in_progress" })]);
    assert.deepEqual(
      groups.map((group) => [group.status, group.tasks.map((item) => item.id)]),
      [
        ["in_progress", [3]],
        ["todo", [2]],
        ["done", [1]],
      ],
    );
  });

  test("open tasks are the ones not done", () => {
    assert.deepEqual(
      openTasks([task({ id: 1 }), task({ id: 2, status: "todo" })]).map((item) => item.id),
      [2],
    );
  });

  test("splits keywords on normal and full-width spaces", () => {
    assert.deepEqual(splitKeywords("  ログイン　画面 auth "), ["ログイン", "画面", "auth"]);
  });

  test("reads task IDs from many forms", () => {
    assert.equal(taskIdFrom(7), 7);
    assert.equal(taskIdFrom("T-0012"), 12);
    assert.equal(taskIdFrom("t12"), 12);
    assert.equal(taskIdFrom({ kind: "task", task: task({ id: 5 }) }), 5);
    assert.equal(taskIdFrom(0), undefined);
    assert.equal(taskIdFrom("T-0000"), undefined);
    assert.equal(taskIdFrom("abc"), undefined);
    assert.equal(taskIdFrom(undefined), undefined);
  });

  test("checks the title length like the CLI does", () => {
    assert.ok(validateTitle("   "));
    assert.equal(validateTitle("a".repeat(60)), undefined);
    assert.ok(validateTitle("a".repeat(61)));
    assert.equal(validateTitle("😀".repeat(60)), undefined); // an emoji is one character
  });
});

// --- html ----------------------------------------------------------------------------

suite("detail panel HTML", () => {
  test("escapes every special character", () => {
    assert.equal(escapeHtml(`<a href="x">'&'</a>`), "&lt;a href=&quot;x&quot;&gt;&#39;&amp;&#39;&lt;/a&gt;");
  });

  test("never lets task text become HTML", () => {
    const html = renderTaskPage(
      task({ title: "<script>alert(1)</script>", summary: "<img src=x onerror=alert(1)>", files: ["<b>.py"] }),
      TASK_LABELS,
    );
    assert.ok(!html.includes("<script>alert"));
    assert.ok(!html.includes("<img"));
    assert.ok(html.includes("&lt;script&gt;"));
    assert.match(html, /Content-Security-Policy" content="default-src 'none'/);
  });

  test("shows the summary, files and tags", () => {
    const html = renderTaskPage(task(), TASK_LABELS);
    assert.ok(html.includes("- added auth"));
    assert.ok(html.includes("src/auth.py"));
    assert.ok(html.includes("claude-code"));
  });

  test("says whether the AI has checked a done task", () => {
    const unchecked = renderTaskPage(task(), TASK_LABELS);
    assert.ok(unchecked.includes("AI check"));
    assert.ok(unchecked.includes("Not checked yet"));

    const checked = renderTaskPage(
      task({ verified_at: "2026-12-03T00:00:00+00:00", checked_at: "2026-12-03T00:00:00+00:00", check_note: "ok" }),
      TASK_LABELS,
    );
    assert.ok(checked.includes("Verified"));
    assert.ok(!checked.includes("Not checked yet"));
  });

  test("the sidebar says Verified only after an AI check", () => {
    const time = formatLocalTime("2026-12-02T01:02:03+00:00");
    assert.equal(taskDescription(task(), "Verified"), time);
    assert.equal(
      taskDescription(task({ verified_at: "2026-12-03T00:00:00+00:00" }), "Verified"),
      `Verified · ${time}`,
    );
  });

  test("shows the note of a failed check on a task that went back", () => {
    const html = renderTaskPage(
      task({
        status: "in_progress",
        completed_at: null,
        checked_at: "2026-12-03T00:00:00+00:00",
        check_note: "<b>500</b> after login",
      }),
      TASK_LABELS,
    );
    assert.ok(html.includes("Check note"));
    assert.ok(html.includes("&lt;b&gt;500&lt;/b&gt; after login"));
    assert.ok(!html.includes("AI check")); // the row is only for done tasks
  });

  test("links evidence tasks with the showTask command only", () => {
    const evidence = task({ id: 42, display_id: "T-0042" });
    const html = renderAnswerPage(
      "Is login done?",
      { verdict: "done", explanation: "Yes.", tasks: [evidence], droppedIds: ["T-0099"] },
      ANSWER_LABELS,
    );
    assert.equal(showTaskLink(evidence), `command:donelog.showTask?${encodeURIComponent("[42]")}`);
    assert.ok(html.includes(escapeHtml(showTaskLink(evidence))));
    assert.ok(html.includes("Removed 1"));
  });

  test("formats times and keeps unknown text", () => {
    assert.match(formatLocalTime("2026-12-02T01:02:03+00:00"), /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
    assert.equal(formatLocalTime("yesterday"), "yesterday");
  });

  test("offers Mark as Done only for open tasks", () => {
    const open = renderTaskPage(task({ id: 7, status: "todo", completed_at: null }), TASK_LABELS);
    assert.ok(open.includes(escapeHtml(commandLink("donelog.markDone", [7]))));
    assert.ok(open.includes(escapeHtml(commandLink("donelog.changeStatus", [7]))));
    assert.ok(open.includes(escapeHtml(commandLink("donelog.copyId", [7]))));

    const done = renderTaskPage(task({ id: 7 }), TASK_LABELS);
    assert.ok(!done.includes("donelog.markDone"));
    assert.ok(done.includes(escapeHtml(commandLink("donelog.changeStatus", [7]))));
  });

  test("links each file with the openFile command, escaped", () => {
    const html = renderTaskPage(task({ files: ["src/a b.py", `x"><script>.py`] }), TASK_LABELS);
    assert.ok(html.includes(escapeHtml(commandLink("donelog.openFile", ["src/a b.py"]))));
    assert.ok(!html.includes("<script>"));
  });

  test("every command link in a page is an allowed panel command", () => {
    const pages = [
      renderTaskPage(task({ status: "in_progress", completed_at: null }), TASK_LABELS),
      renderAnswerPage("q", { verdict: "done", explanation: "", tasks: [task()], droppedIds: [] }, ANSWER_LABELS),
    ];
    const allowed = new Set<string>(PANEL_COMMANDS);
    for (const html of pages) {
      const used = [...html.matchAll(/href="command:([\w.]+)\?/g)].map((match) => match[1] ?? "");
      assert.ok(used.length > 0);
      assert.deepEqual(
        used.filter((command) => !allowed.has(command)),
        [],
      );
    }
  });
});

// --- small helpers -------------------------------------------------------------------

suite("the task form", () => {
  const filled = { type: "submit", title: "  Login page  ", status: "in_progress", summary: "", files: "", tags: "" };

  test("cleans what the form sent: trims, splits files by line and tags by comma", () => {
    const parsed = parseNewTask({
      ...filled,
      summary: "\r\n- Added the form\r\n- Checked it\r\n",
      files: "src/login.ts\n\n  src/api.ts  \nsrc/login.ts",
      tags: "auth, ui、login，auth",
    });
    assert.ok(parsed.ok);
    assert.deepEqual(parsed.task, {
      title: "Login page",
      status: "in_progress",
      summary: "- Added the form\n- Checked it",
      files: ["src/login.ts", "src/api.ts"],
      tags: ["auth", "ui", "login"],
    });
  });

  test("counts an emoji as one character, as Python does", () => {
    assert.ok(parseNewTask({ ...filled, title: "😀".repeat(TITLE_MAX_LENGTH) }).ok);
    assert.ok(!parseNewTask({ ...filled, title: "😀".repeat(TITLE_MAX_LENGTH + 1) }).ok);
  });

  test("refuses what donelog cannot store, with a message", () => {
    const refused: unknown[] = [
      null,
      "add",
      { ...filled, title: 3 },
      { ...filled, tags: undefined },
      { ...filled, title: "   " },
      { ...filled, status: "finished" },
      { ...filled, summary: "x".repeat(SUMMARY_MAX_LENGTH + 1) },
      { ...filled, tags: Array.from({ length: MAX_TAGS + 1 }, (_, index) => `t${index}`).join(",") },
      { ...filled, files: "a".repeat(301) },
    ];
    for (const message of refused) {
      const parsed = parseNewTask(message);
      assert.ok(!parsed.ok, String(JSON.stringify(message)).slice(0, 60));
      assert.ok(parsed.error.length > 0);
    }
  });

  test("the page runs only the script with its nonce, and escapes the labels", () => {
    const labels = { ...taskFormLabels(), heading: "<b>Add</b>", titleMax: TITLE_MAX_LENGTH };
    const html = renderTaskForm(labels, "abc123");
    assert.ok(html.includes("script-src 'nonce-abc123'"));
    assert.ok(html.includes('<script nonce="abc123">'));
    assert.equal(html.split("<script").length - 1, 1, "exactly one script");
    assert.ok(html.includes("&lt;b&gt;Add&lt;/b&gt;"));
    assert.ok(!html.includes("<b>Add</b>"));
    assert.ok(html.includes('value="todo" checked'));
    assert.deepEqual(
      [...html.matchAll(/name="status" value="(\w+)"/g)].map((match) => match[1]),
      ["todo", "in_progress", "done"],
    );
    assert.ok(html.includes('<textarea id="summary"'));
    assert.ok(html.includes(`data-max="${TITLE_MAX_LENGTH}"`));
  });
});

suite("task files, IDs and progress text", () => {
  test("opens only files inside the project (POSIX)", () => {
    assert.equal(resolveTaskFile("/p/app", "src/a.ts", "linux"), "/p/app/src/a.ts");
    assert.equal(resolveTaskFile("/p/app", " ./src/a.ts ", "linux"), "/p/app/src/a.ts");
    assert.equal(resolveTaskFile("/p/app", "/p/app/b.ts", "linux"), "/p/app/b.ts");
    assert.equal(resolveTaskFile("/p/app", "../secret.txt", "linux"), undefined);
    assert.equal(resolveTaskFile("/p/app", "src/../../x", "linux"), undefined);
    assert.equal(resolveTaskFile("/p/app", "/etc/passwd", "linux"), undefined);
    assert.equal(resolveTaskFile("/p/app", "", "linux"), undefined);
    assert.equal(resolveTaskFile("/p/app", ".", "linux"), undefined);
  });

  test("never opens Windows device names or alternate streams", () => {
    for (const name of ["CON", "src/nul.txt", "COM1", "aux .txt", "lpt1.", "a.txt:secret", "CONIN$"]) {
      assert.equal(resolveTaskFile("C:\\p\\app", name, "win32"), undefined, name);
    }
    assert.equal(resolveTaskFile("C:\\p\\app", "src/console.ts", "win32"), "C:\\p\\app\\src\\console.ts");
    assert.equal(resolveTaskFile("C:\\p\\app", "con.d/x.ts", "win32"), undefined);
    assert.equal(resolveTaskFile("/p/app", "CON", "linux"), "/p/app/CON"); // only Windows has devices
  });

  test("a file whose name starts with two dots is still inside", () => {
    assert.equal(isInside("/p/app/..notes", "/p/app", "linux"), true);
    assert.equal(resolveTaskFile("/p/app", "..notes.md", "linux"), "/p/app/..notes.md");
    assert.equal(isInside("C:\\p\\app\\..x", "C:\\p\\app", "win32"), true);
    assert.equal(isInside("/p/x", "/p/app", "linux"), false);
  });

  test("every command a panel link can run is declared in package.json", () => {
    const manifest = JSON.parse(
      fs.readFileSync(path.resolve(__dirname, "..", "..", "package.json"), "utf8"),
    ) as { contributes: { commands: Array<{ command: string }> } };
    const declared = new Set(manifest.contributes.commands.map((item) => item.command));
    assert.deepEqual(
      PANEL_COMMANDS.filter((command) => !declared.has(command)),
      [],
    );
  });

  test("search, Ask AI, Undo and Redo have shortcuts, only in folders that use donelog", () => {
    const manifest = JSON.parse(
      fs.readFileSync(path.resolve(__dirname, "..", "..", "package.json"), "utf8"),
    ) as { contributes: { keybindings: Array<{ command: string; key: string; when: string }> } };
    // Ctrl+Alt+F and Ctrl+Alt+K belong to the Claude Code extension, so donelog keeps away from them.
    const global = manifest.contributes.keybindings.filter((item) => !item.when.includes("focusedView"));
    assert.deepEqual(
      global.map((item) => [item.command, item.key, item.when]),
      [
        ["donelog.search", "ctrl+alt+s", "donelog.ready"],
        ["donelog.ask", "ctrl+alt+a", "donelog.ready"],
        // Ctrl+Z and Ctrl+Y did not reach the task list for the person, so Undo uses Ctrl+Alt.
        ["donelog.undo", "ctrl+alt+z", "donelog.ready"],
        ["donelog.redo", "ctrl+alt+y", "donelog.ready"],
      ],
    );
  });

  test("opens only files inside the project (Windows)", () => {
    assert.equal(resolveTaskFile("C:\\p\\app", "src/a.ts", "win32"), "C:\\p\\app\\src\\a.ts");
    assert.equal(resolveTaskFile("C:\\p\\app", "c:\\P\\APP\\b.ts", "win32"), "c:\\P\\APP\\b.ts");
    assert.equal(resolveTaskFile("C:\\p\\app", "D:\\p\\app\\b.ts", "win32"), undefined);
    assert.equal(resolveTaskFile("C:\\p\\app", "..\\x.txt", "win32"), undefined);
    assert.equal(resolveTaskFile("C:\\p\\app", "\\Windows\\win.ini", "win32"), undefined);
  });

  test("finds the folder with .donelog/ in the parents, like the CLI", () => {
    const root = path.resolve("/work/app");
    const exists = (file: string): boolean => file === path.join(root, ".donelog");
    assert.equal(findProjectRoot(path.join(root, "packages", "web"), exists), root);
    assert.equal(findProjectRoot(root, exists), root);
    const elsewhere = path.resolve("/other");
    assert.equal(findProjectRoot(elsewhere, exists), elsewhere);
  });

  test("writes task IDs like the CLI", () => {
    assert.equal(formatTaskId(7), "T-0007");
    assert.equal(formatTaskId(12345), "T-12345");
  });

  test("the Ask AI progress shows whole seconds", () => {
    assert.match(askProgressMessage(12.7), /12/);
    assert.ok(!askProgressMessage(12.7).includes("13"));
    assert.match(askProgressMessage(-1), /^0/);
  });
});

// --- setup check (donelog doctor) ----------------------------------------------------

suite("setup check", () => {
  const raw = {
    version: "0.1.0",
    errors: 1,
    warnings: 0,
    checks: [
      { id: "project", state: "ok", message: "Using C:\\app\\.donelog", fix: "", action: "" },
      { id: "connection", state: "error", message: "not connected", fix: "Run x", action: "connect" },
      { id: "future", state: "warning", message: "new check", fix: "", action: "something-new" },
    ],
  };

  test("reads the checks, and ignores actions it does not know", () => {
    const result = parseDoctorResult(raw);
    assert.equal(result.errors, 1);
    assert.deepEqual(
      result.checks.map((item) => [item.id, item.state, item.action]),
      [
        ["project", "ok", ""],
        ["connection", "error", "connect"],
        ["future", "warning", ""],
      ],
    );
  });

  test("works with a CLI that sends no actions", () => {
    const old = { ...raw, checks: [{ id: "project", state: "ok", message: "m", fix: "" }] };
    assert.equal(parseDoctorResult(old).checks[0]?.action, "");
  });

  test("rejects unknown states", () => {
    const bad = { ...raw, checks: [{ id: "project", state: "fine", message: "m", fix: "" }] };
    assert.throws(() => parseDoctorResult(bad), OutputShapeError);
  });

  const view: DoctorPage = {
    heading: "Setup Check",
    summary: "1 problem",
    summaryState: "error",
    version: "donelog 0.1.0",
    fixLabel: "How to fix",
    checkAgain: "Check Again",
    rows: [
      { state: "ok", title: "Project", headline: "Ready.", detail: "Ready.", fix: "" },
      {
        state: "error",
        title: "Connection",
        headline: "Not connected.",
        detail: "<b>details</b>",
        fix: "Run `donelog init --connect-claude`",
        button: { label: "Connect Claude Code", command: "donelog.connectClaude" },
      },
      {
        state: "warning",
        title: "Claude Code",
        headline: "Not found.",
        detail: "",
        fix: "",
        button: { label: "How to Install", url: "https://docs.claude.com/en/docs/claude-code/overview" },
      },
    ],
  };

  test("shows each check with its fix, escaped, and offers Check Again", () => {
    const html = renderDoctorPage(view);
    assert.ok(html.includes("&lt;b&gt;details&lt;/b&gt;"));
    assert.ok(!html.includes("<b>details"));
    assert.ok(html.includes("How to fix: Run <code>donelog init --connect-claude</code>"));
    assert.ok(html.includes(escapeHtml(commandLink("donelog.connectClaude", []))));
    assert.ok(html.includes('href="https://docs.claude.com/en/docs/claude-code/overview"'));
    assert.ok(html.includes(escapeHtml(commandLink("donelog.doctor", []))));
    assert.equal(html.split("Ready.").length - 1, 1, "the detail is hidden when it says the same");
  });

  test("shows only the parts in backticks as code", () => {
    assert.equal(withCode("Run `a <b>` now"), "Run <code>a &lt;b&gt;</code> now");
    assert.equal(withCode("one ` backtick"), "one ` backtick");
    assert.equal(withCode("plain & simple"), "plain &amp; simple");
  });

  test("the fix points to the button on the page, or keeps the CLI's words", () => {
    const check = (id: string, state: "ok" | "warning" | "error", fix: string, action: "" | "connect" | "init") => ({
      id,
      state,
      message: "m",
      fix,
      action,
    });
    assert.match(checkFix(check("connection", "warning", "Run x", "connect")), /Connect Claude Code/);
    assert.match(checkFix(check("project", "error", "Run y", "init")), /Start donelog in This Folder/);
    assert.match(checkFix(check("connection", "error", "Remove z", "")), /claude mcp remove donelog -s local/);
    assert.equal(checkFix(check("config", "error", "Fix the file.", "")), "Fix the file.");
    assert.equal(checkFix(check("connection", "ok", "", "")), "");
  });

  test("the Connect button connects without the setup questions", () => {
    const page = doctorPage(parseDoctorResult(raw));
    const connection = page.rows.find((row) => row.title === "Connection");
    assert.deepEqual(connection?.button, { label: "Connect Claude Code", command: "donelog.connectClaude" });
  });

  test("its command links are allowed panel commands", () => {
    const allowed = new Set<string>(PANEL_COMMANDS);
    const used = [...renderDoctorPage(view).matchAll(/href="command:([\w.]+)\?/g)].map((match) => match[1] ?? "");
    assert.deepEqual(
      used.filter((command) => !allowed.has(command)),
      [],
    );
  });
});
