import type { Status, Task } from "./types";

export interface TaskGroup {
  readonly status: Status;
  readonly tasks: readonly Task[];
}

/** Work in progress first, then what is next, then what is finished. */
export const GROUP_ORDER: readonly Status[] = ["in_progress", "todo", "done"];

export function groupByStatus(tasks: readonly Task[]): readonly TaskGroup[] {
  return GROUP_ORDER.map((status) => ({
    status,
    tasks: tasks.filter((task) => task.status === status),
  }));
}

/** Tasks that can still be marked as done, newest first (the CLI order). */
export function openTasks(tasks: readonly Task[]): readonly Task[] {
  return tasks.filter((task) => task.status !== "done");
}

/**
 * The list after `changed` were added or updated: they move to the top, the way
 * the CLI lists tasks (the most recently updated first).
 */
export function putFirst(tasks: readonly Task[], changed: readonly Task[]): readonly Task[] {
  const ids = new Set(changed.map((task) => task.id));
  return [...changed, ...tasks.filter((task) => !ids.has(task.id))];
}

/** The list without the tasks whose IDs are given (after they were deleted). */
export function withoutIds(tasks: readonly Task[], ids: readonly number[]): readonly Task[] {
  const removed = new Set(ids);
  return tasks.filter((task) => !removed.has(task.id));
}

/** Split a search box entry into keywords. `\s` also matches the full-width space "　". */
export function splitKeywords(text: string): readonly string[] {
  return text.split(/\s+/).filter((word) => word !== "");
}
