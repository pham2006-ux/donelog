// What happens when the user runs a donelog command (buttons, menus, palette).
// Most commands also accept arguments, so tests and other extensions can skip the prompts.

import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

import * as vscode from "vscode";

import { type Controller, searchEnvironment } from "./controller";
import { findCommand, isInside } from "./executable";
import { resolveTaskFile } from "./files";
import { splitKeywords } from "./grouping";
import { t } from "./labels";
import { TITLE_MAX_LENGTH, titleLength, validateTitle } from "./newTask";
import type { DetailPanel } from "./panel";
import { formatTaskId, guarded, taskIdFrom, taskPickItems } from "./prompts";
import {
  type TaskActionContext,
  changeStatus,
  copyTaskIds,
  deleteTasks,
  editTask,
  markDone,
  moveTasks,
  redo,
  undo,
} from "./taskActions";
import type { TaskForms } from "./taskForm";
import type { TreeNode } from "./taskTree";
import { STATUSES, type DoctorResult, type ExportResult, type InitResult, type Task } from "./types";

// Kept here too, for the code and tests that import them from this file.
export { TITLE_MAX_LENGTH, formatTaskId, taskIdFrom, titleLength, validateTitle };
const UV_INSTALL_GUIDE = "https://docs.astral.sh/uv/getting-started/installation/";
/** `uv tool install donelog`. The PyPI name must be ours before the extension is published. */
const INSTALL_ARGS: readonly string[] = ["tool", "install", "donelog"];

/** `{ keepFocus: true }` comes from a click in the sidebar. */
function keepsFocus(options: unknown): boolean {
  return typeof options === "object" && options !== null && (options as { keepFocus?: unknown }).keepFocus === true;
}

async function showTask(
  controller: Controller,
  panel: DetailPanel,
  arg: unknown,
  keepFocus = false,
): Promise<Task | undefined> {
  const id = taskIdFrom(arg);
  if (id === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const task = await controller.show(id);
    panel.showTask(task, keepFocus);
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
      (progress, token) => {
        const abort = new AbortController();
        token.onCancellationRequested(() => abort.abort());
        // Show the seconds so far: an answer often takes 10-30 seconds, and a
        // spinner alone looks stuck.
        const started = Date.now();
        progress.report({ message: askProgressMessage(0) });
        const timer = setInterval(() => {
          progress.report({ message: askProgressMessage((Date.now() - started) / 1000) });
        }, ASK_PROGRESS_INTERVAL_MS);
        return controller.ask(question.trim(), abort.signal).finally(() => clearInterval(timer));
      },
    );
    panel.showAnswer(question.trim(), answer);
  });
}

const ASK_PROGRESS_INTERVAL_MS = 1000;

/** "12 s (it usually takes 10-30 s)", shown under "Asking the AI...". */
export function askProgressMessage(elapsedSeconds: number): string {
  return t("{0} s (it usually takes 10–30 s)", Math.max(0, Math.floor(elapsedSeconds)));
}

/**
 * Without arguments, open the Add Task form (title, status, details, files, tags).
 * With a title (from tests or other extensions), add the task right away.
 */
async function addTask(
  controller: Controller,
  forms: TaskForms,
  titleArg: unknown,
  statusArg: unknown,
): Promise<Task | undefined> {
  if (typeof titleArg !== "string") {
    forms.showAdd();
    return undefined;
  }
  const title = titleArg;
  if (validateTitle(title) !== undefined) {
    return undefined;
  }
  const status = STATUSES.find((item) => item === statusArg) ?? "todo";
  return guarded(async () => {
    const task = await controller.add({ title: title.trim(), status, summary: "", files: [], tags: [] });
    void vscode.window.showInformationMessage(t("Added {0}: {1}", task.displayId, task.title));
    return task;
  });
}

/** Open a file named in a task. Only files inside the project folder are opened. */
async function openTaskFile(controller: Controller, arg: unknown): Promise<boolean> {
  if (typeof arg !== "string") {
    return false;
  }
  const folder = controller.folder()?.uri.fsPath;
  const root = controller.projectRoot();
  if (folder === undefined || root === undefined) {
    void vscode.window.showErrorMessage(t("Open a folder first."));
    return false;
  }
  const outside = (): false => {
    void vscode.window.showWarningMessage(t("donelog opens only files inside the project folder: {0}", arg));
    return false;
  };
  const full = resolveTaskFile(root, arg);
  if (full === undefined || !isInside(full, folder, process.platform)) {
    return outside();
  }
  let stat: fs.Stats;
  try {
    // A symbolic link or junction inside the project could point anywhere, so
    // the real location must be inside the project too.
    if (!isInside(fs.realpathSync(full), fs.realpathSync(root), process.platform)) {
      return outside();
    }
    stat = fs.statSync(full);
  } catch {
    void vscode.window.showInformationMessage(t("{0} was not found. It may have been moved or deleted.", arg));
    return false;
  }
  const uri = vscode.Uri.file(full);
  if (stat.isDirectory()) {
    await vscode.commands.executeCommand("revealInExplorer", uri);
  } else {
    await vscode.commands.executeCommand("vscode.open", uri);
  }
  return true;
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

function reportInit(result: InitResult, readyMessage: string): void {
  const status = result.claude?.status;
  if (status === "registered" || status === "already_registered") {
    void vscode.window.showInformationMessage(readyMessage);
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

async function initialize(controller: Controller, panel: DetailPanel, arg: unknown): Promise<InitResult | undefined> {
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
  const outcome = await guarded(async () => {
    const result = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: t("Setting up donelog...") },
      () => controller.initialize(chosen),
    );
    if (chosen.connectClaude) {
      reportInit(result, t("donelog is ready. Restart Claude Code so it starts recording your work in this folder."));
    }
    return result;
  });
  await recheckIfShown(controller, panel);
  return outcome;
}

/**
 * Register donelog with Claude Code in a folder that is already set up. Unlike
 * "Start donelog in This Folder", it asks nothing and leaves CLAUDE.md alone.
 */
async function connectClaude(controller: Controller, panel: DetailPanel): Promise<InitResult | undefined> {
  if (controller.folder() === undefined) {
    void vscode.window.showErrorMessage(t("Open a folder first."));
    return undefined;
  }
  const outcome = await guarded(async () => {
    const result = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: t("Connecting Claude Code...") },
      () => controller.initialize({ addClaudeMd: false, connectClaude: true }),
    );
    reportInit(result, t("Claude Code is connected. Restart Claude Code so it starts recording your work in this folder."));
    return result;
  });
  await recheckIfShown(controller, panel);
  return outcome;
}

/** After a fix from the Setup Check page, check again so the page shows the new state. */
async function recheckIfShown(controller: Controller, panel: DetailPanel): Promise<void> {
  if (panel.showsDoctor) {
    await doctor(controller, panel);
  }
}

async function doctor(controller: Controller, panel: DetailPanel): Promise<DoctorResult | undefined> {
  return guarded(async () => {
    const result = await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: t("Checking the donelog setup...") },
      () => controller.doctor(),
    );
    panel.showDoctor(result);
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

export function registerCommands(
  context: vscode.ExtensionContext,
  controller: Controller,
  panel: DetailPanel,
  forms: TaskForms,
  selection: () => readonly TreeNode[],
): void {
  // Options that skip a question (CLAUDE.md, deleting) are only accepted from the tests.
  const testMode = context.extensionMode === vscode.ExtensionMode.Test;
  const actions: TaskActionContext = { controller, panel, forms, selection };
  // Menus in a tree that allows several selected items pass (clicked item, selected items).
  const commands: Record<string, (...args: unknown[]) => unknown> = {
    "donelog.refresh": () => controller.refresh(),
    "donelog.showTask": (arg, options) => showTask(controller, panel, arg, keepsFocus(options)),
    "donelog.search": (arg) => search(controller, panel, arg),
    "donelog.ask": (arg) => ask(controller, panel, arg),
    "donelog.addTask": (title, status) => addTask(controller, forms, title, status),
    "donelog.markDone": (arg, selected) => markDone(actions, arg, selected),
    "donelog.changeStatus": (arg, second) => changeStatus(actions, arg, second),
    "donelog.editTask": (arg, selected) => editTask(actions, arg, selected),
    "donelog.deleteTasks": (arg, second) => deleteTasks(actions, arg, second, testMode),
    // Not in package.json, so it is not in the Command Palette: drag and drop runs it.
    "donelog.moveTasks": (ids, status) => moveTasks(actions, ids, status),
    "donelog.copyId": (arg, selected) => copyTaskIds(actions, arg, selected),
    "donelog.undo": () => undo(actions),
    "donelog.redo": () => redo(actions),
    "donelog.openFile": (arg) => openTaskFile(controller, arg),
    "donelog.exportMarkdown": (arg) => exportMarkdown(controller, arg),
    "donelog.initialize": (arg) => initialize(controller, panel, testMode ? arg : undefined),
    "donelog.connectClaude": () => connectClaude(controller, panel),
    "donelog.installCli": () => installCli(controller),
    "donelog.doctor": () => doctor(controller, panel),
  };
  for (const [id, handler] of Object.entries(commands)) {
    context.subscriptions.push(vscode.commands.registerCommand(id, handler));
  }
}
