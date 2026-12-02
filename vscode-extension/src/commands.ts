// What happens when the user runs a donelog command (buttons, menus, palette).
// Most commands also accept arguments, so tests and other extensions can skip the prompts.

import * as os from "node:os";
import * as path from "node:path";

import * as vscode from "vscode";

import { DonelogError } from "./cli";
import { type Controller, searchEnvironment } from "./controller";
import { findCommand } from "./executable";
import { openTasks, splitKeywords } from "./grouping";
import { describeError, statusLabels, t } from "./labels";
import type { DetailPanel } from "./panel";
import type { TaskNode } from "./taskTree";
import {
  STATUSES,
  type DoneResult,
  type ExportResult,
  type InitResult,
  type Status,
  type StatusResult,
  type Task,
} from "./types";

export const TITLE_MAX_LENGTH = 60;
const UV_INSTALL_GUIDE = "https://docs.astral.sh/uv/getting-started/installation/";
/** `uv tool install donelog`. The PyPI name must be ours before the extension is published. */
const INSTALL_ARGS: readonly string[] = ["tool", "install", "donelog"];

const STATUS_ICON_NAMES: Readonly<Record<Status, string>> = {
  in_progress: "sync",
  todo: "circle-large-outline",
  done: "pass-filled",
};

function showError(error: unknown): void {
  if (error instanceof DonelogError && error.code === "cancelled") {
    return;
  }
  void vscode.window.showErrorMessage(describeError(error));
}

/** Run a command body and turn any error into a message, so nothing fails silently. */
async function guarded<T>(body: () => Promise<T>): Promise<T | undefined> {
  try {
    return await body();
  } catch (error: unknown) {
    showError(error);
    return undefined;
  }
}

/** A task ID from a tree item, a number, or text such as "T-0001". */
export function taskIdFrom(arg: unknown): number | undefined {
  if (typeof arg === "object" && arg !== null && (arg as TaskNode).kind === "task") {
    return (arg as TaskNode).task.id;
  }
  if (typeof arg === "number" && Number.isSafeInteger(arg) && arg > 0) {
    return arg;
  }
  if (typeof arg === "string") {
    const match = /^\s*(?:t-?)?0*(\d{1,15})\s*$/i.exec(arg);
    const id = match?.[1] === undefined ? Number.NaN : Number(match[1]);
    return Number.isSafeInteger(id) && id > 0 ? id : undefined;
  }
  return undefined;
}

/** Characters as Python counts them (an emoji is one, not two). */
export function titleLength(title: string): number {
  return [...title.trim()].length;
}

export function validateTitle(title: string): string | undefined {
  const length = titleLength(title);
  if (length === 0) {
    return t("Enter a title.");
  }
  if (length > TITLE_MAX_LENGTH) {
    return t("The title has {0} characters. Use {1} or fewer.", length, TITLE_MAX_LENGTH);
  }
  return undefined;
}

interface TaskPickItem extends vscode.QuickPickItem {
  readonly task: Task;
}

function taskPickItems(tasks: readonly Task[]): TaskPickItem[] {
  const labels = statusLabels();
  return tasks.map((task) => ({
    label: `$(${STATUS_ICON_NAMES[task.status]}) ${task.displayId}  ${task.title}`,
    description: labels[task.status],
    detail: task.summary.split(/\r?\n/).find((line) => line.trim() !== "")?.trim() ?? "",
    task,
  }));
}

async function showTask(controller: Controller, panel: DetailPanel, arg: unknown): Promise<Task | undefined> {
  const id = taskIdFrom(arg);
  if (id === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const task = await controller.show(id);
    panel.showTask(task);
    return task;
  });
}

async function search(controller: Controller, panel: DetailPanel, arg: unknown): Promise<void> {
  const query =
    typeof arg === "string"
      ? arg
      : await vscode.window.showInputBox({
          title: t("Search Tasks"),
          prompt: t("Keywords in the title, summary, files or tags. Every word must match."),
          placeHolder: t("e.g. login"),
        });
  const words = splitKeywords(query ?? "");
  if (words.length === 0) {
    return;
  }
  await guarded(async () => {
    const tasks = await vscode.window.withProgress(
      { location: { viewId: "donelog.tasks" } },
      () => controller.search(words),
    );
    if (tasks.length === 0) {
      void vscode.window.showInformationMessage(t("No tasks found for “{0}”.", words.join(" ")));
      return;
    }
    const picked = await vscode.window.showQuickPick(taskPickItems(tasks), {
      title: t("Search Tasks"),
      placeHolder: t("{0} task(s) found. Pick one to see the details.", tasks.length),
      matchOnDescription: true,
      matchOnDetail: true,
    });
    if (picked) {
      panel.showTask(picked.task);
    }
  });
}

async function ask(controller: Controller, panel: DetailPanel, arg: unknown): Promise<void> {
  const question =
    typeof arg === "string"
      ? arg
      : await vscode.window.showInputBox({
          title: t("Ask AI"),
          prompt: t("Ask in plain words. The AI answers only from the recorded tasks."),
          placeHolder: t("e.g. Is the login feature done?"),
        });
  if (question === undefined || question.trim() === "") {
    return;
  }
  await guarded(async () => {
    const answer = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: t("Asking the AI..."), cancellable: true },
      (_progress, token) => {
        const abort = new AbortController();
        token.onCancellationRequested(() => abort.abort());
        return controller.ask(question.trim(), abort.signal);
      },
    );
    panel.showAnswer(question.trim(), answer);
  });
}

interface StatusPickItem extends vscode.QuickPickItem {
  readonly status: Status;
}

async function pickStatus(title: string, placeHolder: string, current?: Status): Promise<Status | undefined> {
  const labels = statusLabels();
  const items: StatusPickItem[] = STATUSES.map((status) => ({
    label: `$(${STATUS_ICON_NAMES[status]}) ${labels[status]}`,
    status,
    ...(status === current ? { description: t("Current") } : {}),
  }));
  const picked = await vscode.window.showQuickPick(items, { title, placeHolder });
  return picked?.status;
}

async function addTask(controller: Controller, titleArg: unknown, statusArg: unknown): Promise<Task | undefined> {
  const title =
    typeof titleArg === "string"
      ? titleArg
      : await vscode.window.showInputBox({
          title: t("Add Task"),
          prompt: t("Task title ({0} characters or fewer)", TITLE_MAX_LENGTH),
          validateInput: validateTitle,
        });
  if (title === undefined || validateTitle(title) !== undefined) {
    return undefined;
  }
  const status =
    STATUSES.find((item) => item === statusArg) ?? (await pickStatus(t("Add Task"), t("Status of the new task")));
  if (status === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const task = await controller.add(title.trim(), status);
    void vscode.window.showInformationMessage(t("Added {0}: {1}", task.displayId, task.title));
    return task;
  });
}

async function markDone(controller: Controller, arg: unknown): Promise<DoneResult | undefined> {
  let id = taskIdFrom(arg);
  if (id === undefined) {
    const candidates = openTasks(controller.tasks);
    if (candidates.length === 0) {
      void vscode.window.showInformationMessage(t("There are no open tasks."));
      return undefined;
    }
    const picked = await vscode.window.showQuickPick(taskPickItems(candidates), {
      title: t("Mark as Done"),
      placeHolder: t("Pick the task to mark as done"),
      matchOnDetail: true,
    });
    id = picked?.task.id;
  }
  if (id === undefined) {
    return undefined;
  }
  const taskId = id;
  return guarded(async () => {
    const result = await controller.markDone(taskId);
    const message = result.alreadyDone
      ? t("{0} is already done.", result.task.displayId)
      : t("Marked {0} as done: {1}", result.task.displayId, result.task.title);
    void vscode.window.showInformationMessage(message);
    return result;
  });
}

async function changeStatus(
  controller: Controller,
  arg: unknown,
  statusArg: unknown,
): Promise<StatusResult | undefined> {
  let id = taskIdFrom(arg);
  if (id === undefined) {
    if (controller.tasks.length === 0) {
      void vscode.window.showInformationMessage(t("There are no tasks."));
      return undefined;
    }
    const picked = await vscode.window.showQuickPick(taskPickItems(controller.tasks), {
      title: t("Change Status"),
      placeHolder: t("Pick the task whose status you want to change"),
      matchOnDetail: true,
    });
    id = picked?.task.id;
  }
  if (id === undefined) {
    return undefined;
  }
  const taskId = id;
  const current = controller.findTask(taskId);
  const name = current === undefined ? `#${taskId}` : `${current.displayId}  ${current.title}`;
  const status =
    STATUSES.find((item) => item === statusArg) ??
    (await pickStatus(t("Change Status"), t("New status of {0}", name), current?.status));
  if (status === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const result = await controller.setStatus(taskId, status);
    const label = statusLabels()[result.task.status];
    const message = result.changed
      ? t("Changed {0} to “{1}”: {2}", result.task.displayId, label, result.task.title)
      : t("{0} is already “{1}”.", result.task.displayId, label);
    void vscode.window.showInformationMessage(message);
    return result;
  });
}

function targetPath(arg: unknown): string | undefined {
  if (arg instanceof vscode.Uri && arg.scheme === "file") {
    return arg.fsPath;
  }
  return typeof arg === "string" && path.isAbsolute(arg) ? arg : undefined;
}

async function exportMarkdown(controller: Controller, arg: unknown): Promise<ExportResult | undefined> {
  let target = targetPath(arg);
  if (target === undefined) {
    const folder = controller.folder();
    const chosen = await vscode.window.showSaveDialog({
      title: t("Export Tasks as Markdown"),
      filters: { Markdown: ["md"] },
      ...(folder ? { defaultUri: vscode.Uri.joinPath(folder.uri, "DONELOG.md") } : {}),
    });
    target = chosen?.fsPath;
  }
  if (target === undefined) {
    return undefined;
  }
  const file = target;
  return guarded(async () => {
    const result = await controller.exportMarkdown(file);
    const open = t("Open");
    void vscode.window
      .showInformationMessage(t("Exported {0} task(s) to {1}.", result.count, result.path), open)
      .then((choice) => {
        if (choice === open) {
          void vscode.window.showTextDocument(vscode.Uri.file(result.path));
        }
      });
    return result;
  });
}

function initOptionsFrom(arg: unknown): { addClaudeMd: boolean; connectClaude: boolean } | undefined {
  if (typeof arg !== "object" || arg === null) {
    return undefined;
  }
  const { addClaudeMd, connectClaude } = arg as Record<string, unknown>;
  if (typeof addClaudeMd === "boolean" && typeof connectClaude === "boolean") {
    return { addClaudeMd, connectClaude };
  }
  return undefined;
}

function reportInit(result: InitResult): void {
  const status = result.claude?.status;
  if (status === "registered" || status === "already_registered") {
    void vscode.window.showInformationMessage(
      t("donelog is ready. Restart Claude Code so it starts recording your work in this folder."),
    );
    return;
  }
  const message =
    status === "claude_not_found"
      ? t("donelog is ready, but Claude Code was not found. Install Claude Code, or connect it yourself with the command.")
      : t("donelog is ready, but connecting Claude Code failed: {0}", result.claude?.message ?? "");
  const copy = t("Copy Command");
  void vscode.window.showWarningMessage(message, copy).then(async (choice) => {
    if (choice === copy) {
      await vscode.env.clipboard.writeText(result.registerCommand);
      void vscode.window.showInformationMessage(t("Copied: {0}", result.registerCommand));
    }
  });
}

async function initialize(controller: Controller, arg: unknown): Promise<InitResult | undefined> {
  const folder = controller.folder();
  if (folder === undefined) {
    void vscode.window.showErrorMessage(t("Open a folder first."));
    return undefined;
  }
  let options = initOptionsFrom(arg);
  if (options === undefined) {
    const withClaudeMd = t("Start and Update CLAUDE.md");
    const withoutClaudeMd = t("Start without CLAUDE.md");
    const choice = await vscode.window.showInformationMessage(
      t("Start donelog in {0}?", folder.name),
      {
        modal: true,
        detail: t(
          "donelog creates .donelog/ in this folder and connects itself to Claude Code. It can also add instructions to CLAUDE.md so that Claude Code records its work. Your existing text in CLAUDE.md is kept.",
        ),
      },
      withClaudeMd,
      withoutClaudeMd,
    );
    if (choice === undefined) {
      return undefined;
    }
    options = { addClaudeMd: choice === withClaudeMd, connectClaude: true };
  }
  const chosen = options;
  return guarded(async () => {
    const result = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: t("Setting up donelog...") },
      () => controller.initialize(chosen),
    );
    if (chosen.connectClaude) {
      reportInit(result);
    }
    return result;
  });
}

async function installCli(controller: Controller): Promise<void> {
  const uv = findCommand("uv", searchEnvironment());
  if (uv === undefined) {
    const guide = t("Open the uv Install Guide");
    const choice = await vscode.window.showWarningMessage(
      t("uv was not found. donelog is installed with uv, a tool that installs Python programs."),
      guide,
    );
    if (choice === guide) {
      void vscode.env.openExternal(vscode.Uri.parse(UV_INSTALL_GUIDE));
    }
    return;
  }
  // Run uv by its full path, without a shell, from the home folder: a shell in the
  // open folder could pick up a uv.exe or uv.bat that the repository ships.
  const terminal = vscode.window.createTerminal({
    name: "donelog: install",
    shellPath: uv,
    shellArgs: [...INSTALL_ARGS],
    cwd: os.homedir(),
  });
  terminal.show();
  const reload = t("Reload");
  const choice = await vscode.window.showInformationMessage(
    t("Installing donelog in the terminal. When it has finished, click Reload."),
    reload,
  );
  if (choice === reload) {
    await controller.refresh();
  }
}

export function registerCommands(context: vscode.ExtensionContext, controller: Controller, panel: DetailPanel): void {
  // Options that skip the CLAUDE.md question are only accepted from the tests.
  const testMode = context.extensionMode === vscode.ExtensionMode.Test;
  const commands: Record<string, (...args: unknown[]) => unknown> = {
    "donelog.refresh": () => controller.refresh(),
    "donelog.showTask": (arg) => showTask(controller, panel, arg),
    "donelog.search": (arg) => search(controller, panel, arg),
    "donelog.ask": (arg) => ask(controller, panel, arg),
    "donelog.addTask": (title, status) => addTask(controller, title, status),
    "donelog.markDone": (arg) => markDone(controller, arg),
    "donelog.changeStatus": (arg, status) => changeStatus(controller, arg, status),
    "donelog.exportMarkdown": (arg) => exportMarkdown(controller, arg),
    "donelog.initialize": (arg) => initialize(controller, testMode ? arg : undefined),
    "donelog.installCli": () => installCli(controller),
  };
  for (const [id, handler] of Object.entries(commands)) {
    context.subscriptions.push(vscode.commands.registerCommand(id, handler));
  }
}
