// End-to-end tests: the real extension in a real VS Code, with the real CLI.
// .vscode-test.mjs prepares the folder with two tasks: "Seed todo" and "Seed done".
import * as assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

import * as vscode from "vscode";

import type { HistoryOutcome } from "../controller";
import type { DonelogApi } from "../extension";
import type { GroupNode, TaskNode } from "../taskTree";
import type { DoctorResult, DoneResult, ExportResult, InitResult, StatusResult, Task } from "../types";

const cli = process.env["DONELOG_TEST_CLI"] ?? "";

async function waitFor(check: () => boolean, timeoutMs = 15_000): Promise<void> {
  const started = Date.now();
  while (!check()) {
    if (Date.now() - started > timeoutMs) {
      throw new Error("timed out");
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
}

function folderPath(): string {
  const folder = vscode.workspace.workspaceFolders?.[0];
  assert.ok(folder, "the test folder is not open");
  return folder.uri.fsPath;
}

/** Change the user setting and wait until the extension host sees the new value. */
async function setCliPath(value: string): Promise<void> {
  await vscode.workspace.getConfiguration("donelog").update("path", value, vscode.ConfigurationTarget.Global);
  await waitFor(() => vscode.workspace.getConfiguration("donelog").inspect<string>("path")?.globalValue === value);
}

suite("donelog extension with the real CLI", () => {
  let api: DonelogApi;

  suiteSetup(async () => {
    assert.ok(cli && fs.existsSync(cli), `DONELOG_TEST_CLI is not a file: ${cli}`);
    await setCliPath(cli);
    const extension = vscode.extensions.getExtension<DonelogApi>("pham2006-ux.donelog");
    assert.ok(extension, "the extension is not installed in the test VS Code");
    api = await extension.activate();
    assert.equal(await api.controller.refresh(), "ready");
  });

  test("shows the tasks grouped by status", () => {
    const groups = api.tree.getChildren() as GroupNode[];
    assert.deepEqual(
      groups.map((group) => group.status),
      ["in_progress", "todo", "done"],
    );
    const titles = (status: string): string[] =>
      (api.tree.getChildren(groups.find((group) => group.status === status)) as TaskNode[]).map(
        (node) => node.task.title,
      );
    assert.ok(titles("todo").includes("Seed todo"));
    assert.ok(titles("done").includes("Seed done"));
  });

  test("tree items show the ID, open the task, and offer Mark as Done", () => {
    const groups = api.tree.getChildren() as GroupNode[];
    const todo = (api.tree.getChildren(groups[1]) as TaskNode[])[0];
    assert.ok(todo);
    const item = api.tree.getTreeItem(todo);
    assert.match(String(item.label), /^T-\d{4} {2}/);
    assert.equal(item.contextValue, "task.todo");
    assert.equal(item.command?.command, "donelog.showTask");
    // A click opens the task but keeps the focus in the list, so Delete reaches it.
    assert.deepEqual(item.command?.arguments, [todo.task.id, { keepFocus: true }]);
  });

  test("a click in the list opens the task without taking the keyboard focus", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Focus stays", "todo");
    assert.ok(added);
    await vscode.commands.executeCommand("donelog.tasks.focus");

    await vscode.commands.executeCommand("donelog.showTask", added.id, { keepFocus: true });

    assert.equal(api.panel.taskId, added.id, "the task is shown");
  });

  test("updates by itself when an agent records a task", async () => {
    execFileSync(cli, ["add", "--status", "in_progress", "--json", "--", "From an agent"], {
      cwd: folderPath(),
    });
    await waitFor(() => api.controller.tasks.some((item) => item.title === "From an agent"));
  });

  test("adds a task and marks it done through the commands", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>(
      "donelog.addTask",
      "Added from VS Code",
      "todo",
    );
    assert.equal(added?.status, "todo");
    assert.equal(api.controller.findTask(added.id)?.title, "Added from VS Code");

    const result = await vscode.commands.executeCommand<DoneResult | undefined>("donelog.markDone", added.id);
    assert.equal(result?.alreadyDone, false);
    assert.equal(api.controller.findTask(added.id)?.status, "done");
  });

  test("the Add Task form stores the details, files and tags, then shows the task", async () => {
    await vscode.commands.executeCommand("donelog.addTask");
    assert.ok(api.forms.isOpen(), "the + button opens the form");
    assert.ok(api.forms.html()?.includes('<textarea id="summary"'));

    const refused = await api.forms.handleMessage({
      type: "submit",
      title: "",
      status: "todo",
      summary: "",
      files: "",
      tags: "",
    });
    assert.equal(refused, undefined);
    assert.ok(api.forms.isOpen(), "a wrong answer keeps the form open");

    const added = await api.forms.handleMessage({
      type: "submit",
      title: "Form with details",
      status: "in_progress",
      summary: '- Added the "login" form\n- Checked it in the browser',
      files: "src/login.ts\nsrc/api.ts",
      tags: "auth、ui",
    });
    assert.ok(added);
    assert.equal(added.summary, '- Added the "login" form\n- Checked it in the browser');
    assert.deepEqual(added.files, ["src/login.ts", "src/api.ts"]);
    assert.deepEqual(added.tags, ["auth", "ui"]);
    assert.equal(added.status, "in_progress");
    assert.equal(added.source, "human");
    assert.ok(!api.forms.isOpen(), "the form closes after adding");
    assert.equal(api.panel.taskId, added.id, "the new task is shown");
    assert.equal(api.controller.findTask(added.id)?.title, "Form with details");

    await vscode.commands.executeCommand("donelog.addTask");
    await api.forms.handleMessage({ type: "cancel" });
    assert.ok(!api.forms.isOpen(), "Cancel closes the form");
  });

  test("changes a status by hand, also back from done", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Status by hand", "done");
    assert.ok(added);

    const back = await vscode.commands.executeCommand<StatusResult | undefined>(
      "donelog.changeStatus",
      added.id,
      "in_progress",
    );
    assert.equal(back?.changed, true);
    assert.equal(api.controller.findTask(added.id)?.status, "in_progress");
    assert.equal(api.controller.findTask(added.id)?.completedAt, null);

    const same = await vscode.commands.executeCommand<StatusResult | undefined>(
      "donelog.changeStatus",
      added.id,
      "in_progress",
    );
    assert.equal(same?.changed, false);
  });

  test("edits a task in the form, filled in with what it had", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Edit me", "todo");
    assert.ok(added);

    const opened = await vscode.commands.executeCommand<Task | undefined>("donelog.editTask", added.id);
    assert.equal(opened?.id, added.id);
    assert.ok(api.forms.isOpen(added.id), "the edit form of that task is open");
    assert.ok(api.forms.html(added.id)?.includes('value="Edit me"'));

    const saved = await api.forms.handleMessage(
      {
        type: "submit",
        title: "Edited from the form",
        status: "in_progress",
        summary: "- Changed by hand",
        files: "src/edited.ts",
        tags: "",
      },
      added.id,
    );
    assert.equal(saved?.title, "Edited from the form");
    assert.equal(saved?.status, "in_progress");
    assert.equal(saved?.summary, "- Changed by hand");
    assert.deepEqual(saved?.files, ["src/edited.ts"]);
    assert.ok(!api.forms.isOpen(added.id), "the form closes after saving");
    assert.equal(api.controller.findTask(added.id)?.title, "Edited from the form", "the sidebar shows it at once");
    assert.equal(api.panel.taskId, added.id, "the saved task is shown");
  });

  test("saving an edit keeps what an AI wrote meanwhile in the boxes the person did not touch", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Shared task", "todo");
    assert.ok(added);
    await vscode.commands.executeCommand("donelog.editTask", added.id);
    const opened = { type: "submit", title: "Shared task", status: "todo", summary: "", files: "", tags: "" };

    // An agent records its work while the form is open.
    execFileSync(cli, ["edit", "--json", "--summary=- The AI added tests", "--file=tests/a.py", "--", String(added.id)], {
      cwd: folderPath(),
    });
    const saved = await api.forms.handleMessage({ ...opened, status: "done" }, added.id);

    assert.equal(saved?.status, "done");
    assert.equal(saved?.summary, "- The AI added tests", "the AI's summary is kept");
    assert.deepEqual(saved?.files, ["tests/a.py"], "the AI's files are kept");
  });

  test("deletes several tasks after the question, and closes the panel of a deleted task", async () => {
    const first = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Delete one", "todo");
    const second = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Delete two", "done");
    assert.ok(first && second);
    await vscode.commands.executeCommand("donelog.showTask", first.id);
    assert.equal(api.panel.taskId, first.id);

    // Only the tests may skip the question, with { confirmed: true }.
    const deleted = await vscode.commands.executeCommand<Task[] | undefined>(
      "donelog.deleteTasks",
      [first.id, second.id],
      { confirmed: true },
    );

    assert.deepEqual(deleted?.map((item) => item.id), [first.id, second.id]);
    assert.equal(api.controller.findTask(first.id), undefined, "gone from the sidebar at once");
    assert.equal(api.panel.taskId, undefined, "the panel of a deleted task closes");
    await api.controller.refresh();
    assert.equal(api.controller.findTask(second.id), undefined, "gone from the task log too");
  });

  test("Undo brings deleted tasks back with the same IDs, and Redo deletes them again", async () => {
    // A Japanese title also checks that the restore input reaches the CLI as UTF-8.
    const first = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "元に戻すタスク", "todo");
    const second = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Undo two", "done");
    assert.ok(first && second);
    await vscode.commands.executeCommand("donelog.deleteTasks", [first.id, second.id], { confirmed: true });

    const undone = await vscode.commands.executeCommand<HistoryOutcome | undefined>("donelog.undo");

    assert.deepEqual(undone?.items.map((item) => item.id), [first.id, second.id]);
    assert.equal(api.controller.findTask(first.id)?.title, "元に戻すタスク", "back in the sidebar at once");
    await api.controller.refresh();
    assert.deepEqual(api.controller.findTask(first.id), first, "back in the task log exactly as it was");
    assert.deepEqual(api.controller.findTask(second.id), second);

    const redone = await vscode.commands.executeCommand<HistoryOutcome | undefined>("donelog.redo");

    assert.ok(redone);
    await api.controller.refresh();
    assert.equal(api.controller.findTask(first.id), undefined, "deleted again");
    assert.equal(api.controller.findTask(second.id), undefined);
  });

  test("Undo pressed while a delete is still running undoes that delete", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Regretted at once", "todo");
    assert.ok(added);

    // Undo right after the dialog, before `donelog delete` (about 0.5 s) has finished.
    const deleting = api.controller.deleteTasks([added.id]);
    const undoing = api.controller.undo();
    await deleting;
    const undone = await undoing;

    assert.deepEqual(undone?.items, [{ id: added.id, expected: null, task: added }]);
    await api.controller.refresh();
    assert.deepEqual(api.controller.findTask(added.id), added);
  });

  test("Undo takes back the newest step first: an edit, then a status change", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Undo in order", "todo");
    assert.ok(added);
    await vscode.commands.executeCommand("donelog.changeStatus", added.id, "done");
    await api.controller.edit(added.id, { title: "Renamed by mistake" });

    await vscode.commands.executeCommand("donelog.undo");
    assert.equal(api.controller.findTask(added.id)?.title, "Undo in order");
    assert.equal(api.controller.findTask(added.id)?.status, "done", "only the edit was taken back");

    await vscode.commands.executeCommand("donelog.undo");
    await api.controller.refresh();
    assert.deepEqual(api.controller.findTask(added.id), added, "as it was added, times included");
  });

  test("Undo leaves a task alone when an AI changed it after the step", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Changed later", "todo");
    assert.ok(added);
    await vscode.commands.executeCommand("donelog.changeStatus", added.id, "in_progress");
    // An agent records its work after the person's step.
    execFileSync(cli, ["edit", "--json", "--summary=- The AI wrote this", "--", String(added.id)], {
      cwd: folderPath(),
    });

    const undone = await vscode.commands.executeCommand<HistoryOutcome | undefined>("donelog.undo");

    assert.equal(undone, undefined, "nothing was put back (an error message says why)");
    await api.controller.refresh();
    assert.equal(api.controller.findTask(added.id)?.status, "in_progress");
    assert.equal(api.controller.findTask(added.id)?.summary, "- The AI wrote this", "the AI's work is kept");
  });

  test("a menu on a selected task acts on every selected task", async () => {
    const one = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Selected one", "todo");
    const two = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Selected two", "todo");
    assert.ok(one && two);
    const nodes: TaskNode[] = [
      { kind: "task", task: one },
      { kind: "task", task: two },
    ];

    const copied = await vscode.commands.executeCommand<string | undefined>("donelog.copyId", nodes[1], nodes);
    assert.equal(copied, `${one.displayId} ${two.displayId}`);

    const results = await vscode.commands.executeCommand<StatusResult[] | undefined>(
      "donelog.markDone",
      nodes[0],
      nodes,
    );
    assert.equal(results?.length, 2);
    assert.equal(api.controller.findTask(one.id)?.status, "done");
    assert.equal(api.controller.findTask(two.id)?.status, "done");
  });

  test("dragging tasks onto a status group changes their status", async () => {
    const one = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Drag one", "todo");
    const two = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Drag two", "in_progress");
    assert.ok(one && two);
    const data = new vscode.DataTransfer();
    api.dragAndDrop.handleDrag(
      [
        { kind: "task", task: one },
        { kind: "task", task: two },
      ],
      data,
    );

    await api.dragAndDrop.handleDrop({ kind: "group", status: "done", tasks: [] }, data);

    assert.equal(api.controller.findTask(one.id)?.status, "done");
    assert.equal(api.controller.findTask(two.id)?.status, "done");
  });

  test("the sidebar keys do nothing when no task is selected, and never open a list", async () => {
    // Nothing is selected in the sidebar during the tests.
    assert.equal(await vscode.commands.executeCommand("donelog.copyId", { selection: true }), undefined);
    assert.equal(await vscode.commands.executeCommand("donelog.editTask", { selection: true }), undefined);
    assert.equal(await vscode.commands.executeCommand("donelog.deleteTasks", { selection: true }), undefined);
  });

  test("searches by keyword", async () => {
    const found = await api.controller.search(["Seed"]);
    assert.deepEqual(found.map((item) => item.title).sort(), ["Seed done", "Seed todo"]);
  });

  test("opens a task in the detail panel", async () => {
    const seed = api.controller.tasks.find((item) => item.title === "Seed todo");
    assert.ok(seed);
    await vscode.commands.executeCommand("donelog.showTask", seed.displayId);
    assert.ok(api.panel.html?.includes("Seed todo"));
    assert.ok(api.panel.allowedCommands.includes("donelog.deleteTasks"), "a task page has its Delete button");
  });

  test("the open detail panel follows status changes", async () => {
    const added = await vscode.commands.executeCommand<Task | undefined>("donelog.addTask", "Panel follows", "todo");
    assert.ok(added);
    await vscode.commands.executeCommand("donelog.showTask", added.id);
    assert.equal(api.panel.taskId, added.id);
    assert.ok(api.panel.html?.includes('class="badge todo"'));
    assert.ok(api.panel.html?.includes("command:donelog.markDone"));

    await vscode.commands.executeCommand("donelog.markDone", added.id);
    await waitFor(() => api.panel.html?.includes('class="badge done"') === true);
    assert.ok(!api.panel.html?.includes("command:donelog.markDone"), "a done task has no Mark as Done button");
  });

  test("copies a task ID", async () => {
    const seed = api.controller.tasks.find((item) => item.title === "Seed todo");
    assert.ok(seed);
    const copied = await vscode.commands.executeCommand<string | undefined>("donelog.copyId", seed.id);
    assert.equal(copied, seed.displayId);
    assert.equal(await vscode.env.clipboard.readText(), seed.displayId);
  });

  test("opens a task's file only when it is inside the project", async () => {
    fs.writeFileSync(path.join(folderPath(), "opened-from-task.txt"), "hello\n");
    const opened = await vscode.commands.executeCommand<boolean>("donelog.openFile", "opened-from-task.txt");
    assert.equal(opened, true);
    await waitFor(() => vscode.window.activeTextEditor?.document.fileName.endsWith("opened-from-task.txt") === true);

    assert.equal(await vscode.commands.executeCommand<boolean>("donelog.openFile", "../outside.txt"), false);
    assert.equal(await vscode.commands.executeCommand<boolean>("donelog.openFile", "missing-file.txt"), false);
  });

  test("does not follow a link inside the project to a folder outside it", async () => {
    const outside = fs.mkdtempSync(path.join(os.tmpdir(), "donelog-outside-"));
    fs.writeFileSync(path.join(outside, "secret.txt"), "secret\n");
    const link = path.join(folderPath(), "link-to-outside");
    fs.symlinkSync(outside, link, process.platform === "win32" ? "junction" : "dir");
    try {
      assert.equal(
        await vscode.commands.executeCommand<boolean>("donelog.openFile", "link-to-outside/secret.txt"),
        false,
      );
    } finally {
      // Remove only the link itself (rmdir removes a Windows junction, not its target).
      if (process.platform === "win32") {
        fs.rmdirSync(link);
      } else {
        fs.unlinkSync(link);
      }
      assert.ok(fs.existsSync(path.join(outside, "secret.txt")), "the target folder is untouched");
    }
  });

  test("checks the setup and shows the result in the panel", async function () {
    this.timeout(180_000); // it may ask the real Claude Code, if one is installed
    const result = await vscode.commands.executeCommand<DoctorResult | undefined>("donelog.doctor");
    assert.ok(result);
    const ids = result.checks.map((item) => item.id);
    assert.deepEqual(ids.slice(0, 2), ["project", "database"]);
    assert.equal(result.checks[0]?.state, "ok");
    assert.ok(api.panel.html?.includes("command:donelog.doctor"), "the page offers Check Again");
    assert.equal(api.panel.taskId, undefined);
    assert.ok(api.panel.showsDoctor);
    assert.ok(!api.panel.allowedCommands.includes("donelog.deleteTasks"), "other pages cannot delete");
  });

  test("a fix started from the Setup Check page checks again", async function () {
    this.timeout(240_000);
    await vscode.commands.executeCommand("donelog.doctor");
    assert.ok(api.panel.showsDoctor);
    // No CLAUDE.md change and no Claude Code registration: only the re-check matters here.
    const result = await vscode.commands.executeCommand<InitResult | undefined>("donelog.initialize", {
      addClaudeMd: false,
      connectClaude: false,
    });
    assert.ok(result);
    assert.ok(api.panel.showsDoctor, "the Setup Check page is still shown, with fresh results");
    assert.ok(api.panel.html?.includes("command:donelog.doctor"));
  });

  test("exports Markdown to a file", async () => {
    const target = path.join(folderPath(), "export-test.md");
    const result = await vscode.commands.executeCommand<ExportResult | undefined>(
      "donelog.exportMarkdown",
      vscode.Uri.file(target),
    );
    assert.ok(result && result.count >= 2);
    assert.ok(fs.readFileSync(target, "utf8").includes("Seed todo"));
  });

  test("initialize can run again without asking when options are given", async () => {
    const result = await vscode.commands.executeCommand<InitResult | undefined>("donelog.initialize", {
      addClaudeMd: false,
      connectClaude: false,
    });
    assert.ok(result);
    assert.equal(path.resolve(result.root).toLowerCase(), path.resolve(folderPath()).toLowerCase());
    assert.equal(result.claude, null);
  });

  test("a wrong donelog.path shows the 'not found' state", async () => {
    try {
      await setCliPath(path.join(folderPath(), "missing", "donelog.exe"));
      assert.equal(await api.controller.refresh(), "cliMissing");
    } finally {
      await setCliPath(cli);
      assert.equal(await api.controller.refresh(), "ready");
    }
  });
});
