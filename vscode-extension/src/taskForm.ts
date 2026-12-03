// The task form in an editor tab: one for adding a task, and one per task being
// edited. The form sends what the person typed; the extension checks it, runs
// `donelog add` or `donelog edit`, and then shows the task.

import { randomBytes } from "node:crypto";

import * as vscode from "vscode";

import type { Controller } from "./controller";
import { describeError, t, taskFormLabels } from "./labels";
import {
  type FormText,
  TITLE_MAX_LENGTH,
  type TaskChanges,
  formTextOf,
  parseNewTask,
  parseTaskChanges,
} from "./newTask";
import { type TaskFormLabels, renderTaskForm } from "./taskFormHtml";
import type { Task } from "./types";

function messageType(message: unknown): unknown {
  return typeof message === "object" && message !== null ? (message as { type?: unknown }).type : undefined;
}

/** "add", or "edit:7" for the form that edits task 7. */
function formKey(taskId: number | undefined): string {
  return taskId === undefined ? "add" : `edit:${taskId}`;
}

function nonce(): string {
  return randomBytes(16).toString("hex");
}

export class TaskForms implements vscode.Disposable {
  private readonly panels = new Map<string, vscode.WebviewPanel>();
  private readonly busy = new Set<string>();
  /** What each edit form showed when it opened, to find the boxes the person changed. */
  private readonly shown = new Map<number, FormText>();

  constructor(
    private readonly controller: Controller,
    private readonly onSaved: (task: Task) => void,
  ) {}

  /** True while the Add form (no ID) or the Edit form of a task is open. */
  isOpen(taskId?: number): boolean {
    return this.panels.has(formKey(taskId));
  }

  /** The page of a form (used by the tests). */
  html(taskId?: number): string | undefined {
    return this.panels.get(formKey(taskId))?.webview.html;
  }

  showAdd(): void {
    this.open(undefined, t("Add Task"), () => renderTaskForm(this.labels(undefined), nonce()));
  }

  /** Open the form filled in with the task. A second call for the same task shows the open form. */
  showEdit(task: Task): void {
    if (!this.isOpen(task.id)) {
      this.shown.set(task.id, formTextOf(task));
    }
    this.open(task.id, t("Edit {0}", task.displayId), () =>
      renderTaskForm(this.labels(task.displayId), nonce(), task),
    );
  }

  /** Close the Edit forms of these tasks (they were deleted). */
  closeEdits(taskIds: readonly number[]): void {
    for (const id of taskIds) {
      this.panels.get(formKey(id))?.dispose();
    }
  }

  /** The tasks that have an Edit form open. */
  get editedIds(): readonly number[] {
    return [...this.shown.keys()];
  }

  /** Answer a message from a form. Public so the tests can fill in the forms. */
  async handleMessage(message: unknown, taskId?: number): Promise<Task | undefined> {
    const key = formKey(taskId);
    const type = messageType(message);
    if (type === "cancel") {
      // Once saving has started, Cancel cannot stop it; the form closes when it is done.
      if (!this.busy.has(key)) {
        this.panels.get(key)?.dispose();
      }
      return undefined;
    }
    if (type !== "submit" || this.busy.has(key)) {
      return undefined;
    }
    this.busy.add(key);
    try {
      const task = taskId === undefined ? await this.add(key, message) : await this.save(key, taskId, message);
      if (task !== undefined) {
        this.panels.get(key)?.dispose();
        this.onSaved(task);
      }
      return task;
    } catch (error: unknown) {
      this.showError(key, describeError(error));
      return undefined;
    } finally {
      this.busy.delete(key);
    }
  }

  private async add(key: string, message: unknown): Promise<Task | undefined> {
    const parsed = parseNewTask(message);
    if (!parsed.ok) {
      this.showError(key, parsed.error);
      return undefined;
    }
    const task = await this.controller.add(parsed.task);
    void vscode.window.showInformationMessage(t("Added {0}: {1}", task.displayId, task.title));
    return task;
  }

  private async save(key: string, taskId: number, message: unknown): Promise<Task | undefined> {
    const shown = this.shown.get(taskId);
    const parsed = shown === undefined ? undefined : parseTaskChanges(message, shown);
    if (parsed === undefined || !parsed.ok) {
      this.showError(key, parsed?.error ?? t("The form sent something unexpected. Close it and try again."));
      return undefined;
    }
    if (Object.keys(parsed.changes).length === 0) {
      const task = await this.controller.show(taskId);
      void vscode.window.showInformationMessage(t("{0} has no changes.", task.displayId));
      return task;
    }
    return this.saveChanges(taskId, parsed.changes);
  }

  private async saveChanges(taskId: number, changes: TaskChanges): Promise<Task> {
    const result = await this.controller.edit(taskId, changes);
    const message = result.changed
      ? t("Saved {0}: {1}", result.task.displayId, result.task.title)
      : t("{0} has no changes.", result.task.displayId);
    void vscode.window.showInformationMessage(message);
    return result.task;
  }

  private labels(displayId: string | undefined): TaskFormLabels {
    return { ...taskFormLabels(displayId), titleMax: TITLE_MAX_LENGTH };
  }

  private open(taskId: number | undefined, title: string, render: () => string): void {
    const key = formKey(taskId);
    const existing = this.panels.get(key);
    if (existing !== undefined) {
      existing.reveal();
      return;
    }
    const viewType = taskId === undefined ? "donelog.addTask" : "donelog.editTask";
    const panel = vscode.window.createWebviewPanel(viewType, title, vscode.ViewColumn.Active, {
      enableScripts: true,
      enableCommandUris: false,
      localResourceRoots: [],
      // Keep what was typed when the person looks at another tab for a moment.
      retainContextWhenHidden: true,
    });
    panel.webview.html = render();
    panel.webview.onDidReceiveMessage((message: unknown) => {
      void this.handleMessage(message, taskId);
    });
    panel.onDidDispose(() => {
      this.panels.delete(key);
      this.busy.delete(key);
      if (taskId !== undefined) {
        this.shown.delete(taskId);
      }
    });
    this.panels.set(key, panel);
  }

  private showError(key: string, text: string): void {
    void this.panels.get(key)?.webview.postMessage({ type: "error", message: text });
  }

  dispose(): void {
    for (const panel of [...this.panels.values()]) {
      panel.dispose();
    }
  }
}
