// Undo and Redo of what the person did in the editor (add, edit, status, delete).
// The history lives only in this window: it is gone when VS Code closes.
//
// Each step remembers every task before and after it. Undo writes "before" back
// and Redo writes "after" back, through `donelog restore`. The CLI first checks
// that each task still looks the way the step left it, so a change that an AI
// made in the meantime is never overwritten.

import type { Task } from "./types";

/** One task before and after a step. Null: the task did not exist (before an add, after a delete). */
export interface TaskChange {
  readonly id: number;
  readonly before: Task | null;
  readonly after: Task | null;
}

export interface UndoStep {
  /** What the step did, for "Undone: …", such as "deleting T-0003". */
  readonly label: string;
  /** The folder whose task log the step changed. Undo writes only there. */
  readonly folder: string;
  readonly changes: readonly TaskChange[];
}

/** One entry of `donelog restore`: write `task` if the task now looks like `expected`. */
export interface RestoreItem {
  readonly id: number;
  readonly expected: Task | null;
  readonly task: Task | null;
}

export type Direction = "undo" | "redo";

/** Enough for a working session; older steps are dropped. */
export const HISTORY_LIMIT = 100;

/** What `donelog restore` must write to undo or redo a step. */
export function restoreItems(step: UndoStep, direction: Direction): readonly RestoreItem[] {
  return step.changes.map((change) =>
    direction === "undo"
      ? { id: change.id, expected: change.after, task: change.before }
      : { id: change.id, expected: change.before, task: change.after },
  );
}

/** Newest first, the order of `donelog list` (ORDER BY updated_at DESC, id DESC). */
function newestFirst(a: Task, b: Task): number {
  if (a.updatedAt !== b.updatedAt) {
    return a.updatedAt < b.updatedAt ? 1 : -1;
  }
  return b.id - a.id;
}

/**
 * The list after a restore. The tasks get their old update times back, so they
 * also go back to where they were in the list.
 */
export function applyRestore(tasks: readonly Task[], items: readonly RestoreItem[]): readonly Task[] {
  const ids = new Set(items.map((item) => item.id));
  const restored = items.flatMap((item) => (item.task === null ? [] : [item.task]));
  return [...tasks.filter((task) => !ids.has(task.id)), ...restored].sort(newestFirst);
}

/**
 * The steps that can be undone (past) and redone (future). Like in a text editor,
 * a new step clears the steps that were undone.
 */
export class UndoHistory {
  private past: readonly UndoStep[] = [];
  private future: readonly UndoStep[] = [];

  constructor(private readonly limit = HISTORY_LIMIT) {}

  get canUndo(): boolean {
    return this.past.length > 0;
  }

  get canRedo(): boolean {
    return this.future.length > 0;
  }

  record(step: UndoStep): void {
    if (step.changes.length === 0) {
      return;
    }
    this.past = [...this.past, step].slice(-this.limit);
    this.future = [];
  }

  /** The step that Undo or Redo would take next. */
  next(direction: Direction): UndoStep | undefined {
    return (direction === "undo" ? this.past : this.future).at(-1);
  }

  /**
   * Move `step` to the other side after it was undone or redone. A step that is
   * no longer there (the history was cleared meanwhile) is not brought back.
   */
  moved(step: UndoStep, direction: Direction): void {
    if (!(direction === "undo" ? this.past : this.future).includes(step)) {
      return;
    }
    if (direction === "undo") {
      this.past = this.past.filter((item) => item !== step);
      this.future = [...this.future, step];
    } else {
      this.future = this.future.filter((item) => item !== step);
      this.past = [...this.past, step];
    }
  }

  /** Drop a step that can no longer be applied (a task changed after it). */
  forget(step: UndoStep): void {
    this.past = this.past.filter((item) => item !== step);
    this.future = this.future.filter((item) => item !== step);
  }

  clear(): void {
    this.past = [];
    this.future = [];
  }
}
