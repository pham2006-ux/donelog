// Small pieces the commands share: error messages, quick picks, and reading
// task IDs from command arguments (menus, keys, panel links, tests).

import * as vscode from "vscode";

import { DonelogError } from "./cli";
import { describeError, statusLabels, t } from "./labels";
import type { TaskNode } from "./taskTree";
import { STATUSES, type Status, type Task } from "./types";

export const STATUS_ICON_NAMES: Readonly<Record<Status, string>> = {
  in_progress: "sync",
  todo: "circle-large-outline",
  done: "pass-filled",
};

export function showError(error: unknown): void {
  if (error instanceof DonelogError && error.code === "cancelled") {
    return;
  }
  void vscode.window.showErrorMessage(describeError(error));
}

/** Run a command body and turn any error into a message, so nothing fails silently. */
export async function guarded<T>(body: () => Promise<T>): Promise<T | undefined> {
  try {
    return await body();
  } catch (error: unknown) {
    showError(error);
    return undefined;
  }
}

/** "T-0007", the way the CLI writes task IDs. */
export function formatTaskId(id: number): string {
  return `T-${String(id).padStart(4, "0")}`;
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

function idsOf(items: readonly unknown[]): number[] {
  const ids = items.map(taskIdFrom).filter((id): id is number => id !== undefined);
  return [...new Set(ids)];
}

/**
 * The tasks a command acts on, picked the way Windows Explorer does it.
 * From a menu, VS Code passes the clicked item and every selected item: the
 * selection counts when the clicked item is part of it, otherwise only the
 * clicked item does. Tests, panel links and drag and drop pass an ID or a list.
 */
export function taskIdsFrom(arg: unknown, selected?: unknown): number[] {
  const clicked = taskIdFrom(arg);
  if (Array.isArray(selected)) {
    const ids = idsOf(selected);
    if (clicked === undefined || ids.includes(clicked)) {
      return ids;
    }
    return [clicked];
  }
  if (Array.isArray(arg)) {
    return idsOf(arg);
  }
  return clicked === undefined ? [] : [clicked];
}

/**
 * The keyboard shortcuts in the sidebar (Delete, F2, Ctrl+C) pass `{ selection: true }`,
 * so the command acts on the selected tasks and never opens a list to pick from.
 */
export function isSelectionArg(arg: unknown): boolean {
  return typeof arg === "object" && arg !== null && (arg as { selection?: unknown }).selection === true;
}

interface TaskPickItem extends vscode.QuickPickItem {
  readonly task: Task;
}

export function taskPickItems(tasks: readonly Task[]): TaskPickItem[] {
  const labels = statusLabels();
  return tasks.map((task) => ({
    label: `$(${STATUS_ICON_NAMES[task.status]}) ${task.displayId}  ${task.title}`,
    description: labels[task.status],
    detail: task.summary.split(/\r?\n/).find((line) => line.trim() !== "")?.trim() ?? "",
    task,
  }));
}

/** Let the person pick one task. */
export async function pickTask(
  tasks: readonly Task[],
  title: string,
  placeHolder: string,
): Promise<number | undefined> {
  const picked = await vscode.window.showQuickPick(taskPickItems(tasks), { title, placeHolder, matchOnDetail: true });
  return picked?.task.id;
}

/** Let the person tick several tasks. */
export async function pickTasks(tasks: readonly Task[], title: string, placeHolder: string): Promise<number[]> {
  const picked = await vscode.window.showQuickPick(taskPickItems(tasks), {
    title,
    placeHolder,
    matchOnDetail: true,
    canPickMany: true,
  });
  return (picked ?? []).map((item) => item.task.id);
}

interface StatusPickItem extends vscode.QuickPickItem {
  readonly status: Status;
}

export async function pickStatus(title: string, placeHolder: string, current?: Status): Promise<Status | undefined> {
  const labels = statusLabels();
  const items: StatusPickItem[] = STATUSES.map((status) => ({
    label: `$(${STATUS_ICON_NAMES[status]}) ${labels[status]}`,
    status,
    ...(status === current ? { description: t("Current") } : {}),
  }));
  const picked = await vscode.window.showQuickPick(items, { title, placeHolder });
  return picked?.status;
}
