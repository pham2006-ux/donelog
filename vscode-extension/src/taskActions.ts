// Commands that change tasks: mark done, change status, move (drag and drop),
// copy IDs, edit, delete, undo and redo. Like files in Windows Explorer, they act on every
// selected task; see taskIdsFrom for how the tasks are picked.

import * as vscode from "vscode";

import type { Controller, HistoryOutcome } from "./controller";
import { openTasks } from "./grouping";
import { statusLabels, t, undoKey } from "./labels";
import type { DetailPanel } from "./panel";
import {
  formatTaskId,
  guarded,
  isSelectionArg,
  pickStatus,
  pickTask,
  pickTasks,
  taskIdsFrom,
} from "./prompts";
import type { TaskForms } from "./taskForm";
import type { TreeNode } from "./taskTree";
import { STATUSES, type DoneResult, type Status, type StatusResult, type Task } from "./types";

export interface TaskActionContext {
  readonly controller: Controller;
  readonly panel: DetailPanel;
  readonly forms: TaskForms;
  /** The items selected in the sidebar now. */
  readonly selection: () => readonly TreeNode[];
}

const STATUS_BAR_MS = 4000;
/** The confirmation lists this many tasks by name; the rest are counted. */
const MAX_LISTED = 10;

/** The task IDs to act on. `fromKeys` is true for the sidebar shortcuts. */
function targets(ctx: TaskActionContext, arg: unknown, selected?: unknown): { ids: number[]; fromKeys: boolean } {
  if (isSelectionArg(arg)) {
    return { ids: taskIdsFrom(ctx.selection()), fromKeys: true };
  }
  return { ids: taskIdsFrom(arg, selected), fromKeys: false };
}

function taskName(controller: Controller, id: number): string {
  const task = controller.findTask(id);
  return task === undefined ? formatTaskId(id) : `${task.displayId}  ${task.title}`;
}

/** A message for several tasks given the same status. */
function reportMany(results: readonly StatusResult[], status: Status): void {
  const label = statusLabels()[status];
  const changed = results.filter((result) => result.changed).length;
  const message =
    changed === 0 ? t("The tasks are already “{0}”.", label) : t("Changed {0} task(s) to “{1}”.", changed, label);
  void vscode.window.showInformationMessage(message);
}

export async function markDone(
  ctx: TaskActionContext,
  arg: unknown,
  selected?: unknown,
): Promise<DoneResult | readonly StatusResult[] | undefined> {
  const { controller } = ctx;
  const { ids, fromKeys } = targets(ctx, arg, selected);
  if (ids.length === 0 && !fromKeys) {
    const candidates = openTasks(controller.tasks);
    if (candidates.length === 0) {
      void vscode.window.showInformationMessage(t("There are no open tasks."));
      return undefined;
    }
    const picked = await pickTask(candidates, t("Mark as Done"), t("Pick the task to mark as done"));
    if (picked !== undefined) {
      ids.push(picked);
    }
  }
  const [first] = ids;
  if (first === undefined) {
    return undefined;
  }
  if (ids.length > 1) {
    return guarded(async () => {
      const results = await controller.setStatus(ids, "done");
      reportMany(results, "done");
      return results;
    });
  }
  return guarded(async () => {
    const result = await controller.markDone(first);
    const message = result.alreadyDone
      ? t("{0} is already done.", result.task.displayId)
      : t("Marked {0} as done: {1}", result.task.displayId, result.task.title);
    void vscode.window.showInformationMessage(message);
    return result;
  });
}

/**
 * Change the status of one task or of the selection. The second argument is
 * the new status (from tests and other extensions) or the selection (from a menu).
 */
export async function changeStatus(
  ctx: TaskActionContext,
  arg: unknown,
  second: unknown,
): Promise<StatusResult | readonly StatusResult[] | undefined> {
  const { controller } = ctx;
  const given = STATUSES.find((item) => item === second);
  const { ids, fromKeys } = targets(ctx, arg, Array.isArray(second) ? second : undefined);
  if (ids.length === 0 && !fromKeys) {
    if (controller.tasks.length === 0) {
      void vscode.window.showInformationMessage(t("There are no tasks."));
      return undefined;
    }
    const picked = await pickTask(
      controller.tasks,
      t("Change Status"),
      t("Pick the task whose status you want to change"),
    );
    if (picked !== undefined) {
      ids.push(picked);
    }
  }
  const [first] = ids;
  if (first === undefined) {
    return undefined;
  }
  const current = ids.length === 1 ? controller.findTask(first)?.status : undefined;
  const placeHolder =
    ids.length === 1 ? t("New status of {0}", taskName(controller, first)) : t("New status of {0} tasks", ids.length);
  const status = given ?? (await pickStatus(t("Change Status"), placeHolder, current));
  if (status === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const results = await controller.setStatus(ids, status);
    const [result] = results;
    if (results.length !== 1 || result === undefined) {
      reportMany(results, status);
      return results;
    }
    const label = statusLabels()[result.task.status];
    const message = result.changed
      ? t("Changed {0} to “{1}”: {2}", result.task.displayId, label, result.task.title)
      : t("{0} is already “{1}”.", result.task.displayId, label);
    void vscode.window.showInformationMessage(message);
    return result;
  });
}

/** Drag and drop: give the dragged tasks the status of the group they were dropped on. */
export async function moveTasks(
  ctx: TaskActionContext,
  idsArg: unknown,
  statusArg: unknown,
): Promise<readonly StatusResult[] | undefined> {
  const ids = taskIdsFrom(idsArg);
  const status = STATUSES.find((item) => item === statusArg);
  if (ids.length === 0 || status === undefined) {
    return undefined;
  }
  return guarded(async () => {
    const results = await ctx.controller.setStatus(ids, status);
    const changed = results.filter((result) => result.changed).length;
    // The tree already shows the move, so a quiet note is enough.
    vscode.window.setStatusBarMessage(t("Moved {0} task(s) to “{1}”.", changed, statusLabels()[status]), STATUS_BAR_MS);
    return results;
  });
}

/** Copy the IDs of the selected tasks, such as "T-0001 T-0003" (the CLI takes them this way). */
export async function copyTaskIds(
  ctx: TaskActionContext,
  arg: unknown,
  selected?: unknown,
): Promise<string | undefined> {
  const { ids } = targets(ctx, arg, selected);
  if (ids.length === 0) {
    return undefined;
  }
  const text = ids.map((id) => ctx.controller.findTask(id)?.displayId ?? formatTaskId(id)).join(" ");
  await vscode.env.clipboard.writeText(text);
  vscode.window.setStatusBarMessage(t("Copied: {0}", text), STATUS_BAR_MS);
  return text;
}

/** Open the edit form of a task: the clicked one, the first selected one, or one picked from a list. */
export async function editTask(ctx: TaskActionContext, arg: unknown, selected?: unknown): Promise<Task | undefined> {
  const { controller } = ctx;
  const { ids, fromKeys } = targets(ctx, arg, selected);
  let id: number | undefined = ids[0];
  if (id === undefined && !fromKeys) {
    if (controller.tasks.length === 0) {
      void vscode.window.showInformationMessage(t("There are no tasks."));
      return undefined;
    }
    id = await pickTask(controller.tasks, t("Edit Task"), t("Pick the task to edit"));
  }
  if (id === undefined) {
    return undefined;
  }
  const taskId = id;
  return guarded(async () => {
    const task = await controller.show(taskId);
    ctx.forms.showEdit(task);
    return task;
  });
}

/** Ask before deleting: the tasks are removed from the task log for good. */
async function confirmDelete(controller: Controller, ids: readonly number[]): Promise<boolean> {
  const names = ids.map((id) => taskName(controller, id));
  const listed = names.slice(0, MAX_LISTED);
  if (names.length > MAX_LISTED) {
    listed.push(t("…and {0} more", names.length - MAX_LISTED));
  }
  const message = ids.length === 1 ? t("Delete “{0}”?", names[0] ?? "") : t("Delete {0} tasks?", ids.length);
  const bringBack = t("Until you close VS Code, {0} brings them back.", undoKey());
  const detail = [...(ids.length === 1 ? [] : [...listed, ""]), bringBack].join("\n");
  const remove = t("Delete");
  const choice = await vscode.window.showWarningMessage(message, { modal: true, detail }, remove);
  return choice === remove;
}

function isConfirmedArg(arg: unknown): boolean {
  return typeof arg === "object" && arg !== null && (arg as { confirmed?: unknown }).confirmed === true;
}

/**
 * Delete the clicked task, the selection, or tasks picked from a list. It always
 * asks first; only the tests may skip the question, with `{ confirmed: true }`.
 */
export async function deleteTasks(
  ctx: TaskActionContext,
  arg: unknown,
  second: unknown,
  testMode: boolean,
): Promise<readonly Task[] | undefined> {
  const { controller } = ctx;
  const confirmed = testMode && isConfirmedArg(second);
  const { ids, fromKeys } = targets(ctx, arg, confirmed ? undefined : second);
  if (ids.length === 0 && !fromKeys) {
    if (controller.tasks.length === 0) {
      void vscode.window.showInformationMessage(t("There are no tasks."));
      return undefined;
    }
    ids.push(...(await pickTasks(controller.tasks, t("Delete Tasks"), t("Tick the tasks to delete"))));
  }
  if (ids.length === 0 || (!confirmed && !(await confirmDelete(controller, ids)))) {
    return undefined;
  }
  return guarded(async () => {
    const deleted = await controller.deleteTasks(ids);
    const deletedIds = deleted.map((task) => task.id);
    ctx.panel.closeTasks(deletedIds);
    ctx.forms.closeEdits(deletedIds);
    vscode.window.setStatusBarMessage(t("Deleted {0} task(s).", deleted.length), STATUS_BAR_MS);
    return deleted;
  });
}

/**
 * Undo or redo the person's latest step in this window (Ctrl+Alt+Z, Ctrl+Alt+Y). The
 * list shows the result, so a quiet note in the status bar is enough.
 */
async function stepHistory(ctx: TaskActionContext, direction: "undo" | "redo"): Promise<HistoryOutcome | undefined> {
  return guarded(async () => {
    const outcome = direction === "undo" ? await ctx.controller.undo() : await ctx.controller.redo();
    if (outcome === undefined) {
      const nothing = direction === "undo" ? t("Nothing to undo.") : t("Nothing to redo.");
      vscode.window.setStatusBarMessage(nothing, STATUS_BAR_MS);
      return undefined;
    }
    const removed = outcome.items.filter((item) => item.task === null).map((item) => item.id);
    ctx.panel.closeTasks(removed);
    ctx.forms.closeEdits(removed);
    const done = direction === "undo" ? t("Undone: {0}", outcome.label) : t("Redone: {0}", outcome.label);
    vscode.window.setStatusBarMessage(done, STATUS_BAR_MS);
    return outcome;
  });
}

export function undo(ctx: TaskActionContext): Promise<HistoryOutcome | undefined> {
  return stepHistory(ctx, "undo");
}

export function redo(ctx: TaskActionContext): Promise<HistoryOutcome | undefined> {
  return stepHistory(ctx, "redo");
}
