// End-to-end tests: the real extension in a real VS Code, with the real CLI.
// .vscode-test.mjs prepares the folder with two tasks: "Seed todo" and "Seed done".
import * as assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";

import * as vscode from "vscode";

import type { DonelogApi } from "../extension";
import type { GroupNode, TaskNode } from "../taskTree";
import type { DoneResult, ExportResult, InitResult, StatusResult, Task } from "../types";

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

  test("searches by keyword", async () => {
    const found = await api.controller.search(["Seed"]);
    assert.deepEqual(found.map((item) => item.title).sort(), ["Seed done", "Seed todo"]);
  });

  test("opens a task in the detail panel", async () => {
    const seed = api.controller.tasks.find((item) => item.title === "Seed todo");
    assert.ok(seed);
    await vscode.commands.executeCommand("donelog.showTask", seed.displayId);
    assert.ok(api.panel.html?.includes("Seed todo"));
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
