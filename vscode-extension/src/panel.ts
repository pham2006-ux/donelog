// One editor tab that shows a task, an AI answer, or the Setup Check.

import * as vscode from "vscode";

import {
  ANSWER_PAGE_COMMANDS,
  DOCTOR_PAGE_COMMANDS,
  TASK_PAGE_COMMANDS,
  renderAnswerPage,
  renderDoctorPage,
  renderTaskPage,
} from "./html";
import { answerLabels, doctorPage, taskLabels } from "./labels";
import type { Answer, DoctorResult, Task } from "./types";

/** "focus": move the keyboard focus to the panel. "keep": show it, focus stays. "none": do not bring it forward. */
type Reveal = "focus" | "keep" | "none";

export class DetailPanel implements vscode.Disposable {
  private panel: vscode.WebviewPanel | undefined;
  private shownTaskId: number | undefined;
  private shownDoctor = false;
  /** The commands the page on screen may run, joined with spaces. */
  private allowed = "";

  /** The HTML on screen now (used by the tests). */
  get html(): string | undefined {
    return this.panel?.webview.html;
  }

  /** The commands the page on screen may run (used by the tests). */
  get allowedCommands(): readonly string[] {
    return this.panel === undefined ? [] : this.allowed.split(" ");
  }

  /** True while the panel shows the Setup Check page. */
  get showsDoctor(): boolean {
    return this.panel !== undefined && this.shownDoctor;
  }

  /** The task on screen now, if the panel shows a task. */
  get taskId(): number | undefined {
    return this.panel === undefined ? undefined : this.shownTaskId;
  }

  /**
   * Show a task. `keepFocus` leaves the keyboard focus where it is: a click in the
   * sidebar opens the task like a preview in Explorer, and Delete, F2 and the
   * arrow keys still go to the list.
   */
  showTask(task: Task, keepFocus = false): void {
    this.shownTaskId = task.id;
    this.shownDoctor = false;
    const html = renderTaskPage(task, taskLabels());
    this.show(`donelog: ${task.displayId}`, html, TASK_PAGE_COMMANDS, keepFocus ? "keep" : "focus");
  }

  showAnswer(question: string, answer: Answer): void {
    this.shownTaskId = undefined;
    this.shownDoctor = false;
    const html = renderAnswerPage(question, answer, answerLabels());
    this.show(`donelog: ${vscode.l10n.t("Answer")}`, html, ANSWER_PAGE_COMMANDS, "focus");
  }

  showDoctor(result: DoctorResult): void {
    this.shownTaskId = undefined;
    this.shownDoctor = true;
    const html = renderDoctorPage(doctorPage(result));
    this.show(`donelog: ${vscode.l10n.t("Setup Check")}`, html, DOCTOR_PAGE_COMMANDS, "focus");
  }

  /**
   * After the task log changes, show the newest state of the task on screen, so
   * the panel never says "In progress" for a task that is already done.
   */
  update(findTask: (id: number) => Task | undefined): void {
    const id = this.taskId;
    const task = id === undefined ? undefined : findTask(id);
    if (task !== undefined) {
      this.show(`donelog: ${task.displayId}`, renderTaskPage(task, taskLabels()), TASK_PAGE_COMMANDS, "none");
    }
  }

  /** Close the panel if it shows one of these tasks (they were deleted). */
  closeTasks(taskIds: readonly number[]): void {
    const id = this.taskId;
    if (id !== undefined && taskIds.includes(id)) {
      this.panel?.dispose();
    }
  }

  private show(title: string, html: string, commands: readonly string[], reveal: Reveal): void {
    const allowed = commands.join(" ");
    const options: vscode.WebviewOptions = {
      enableScripts: false,
      enableCommandUris: [...commands],
      localResourceRoots: [],
    };
    if (this.panel === undefined) {
      const panel = vscode.window.createWebviewPanel(
        "donelog.detail",
        title,
        { viewColumn: vscode.ViewColumn.Active, preserveFocus: reveal !== "focus" },
        options,
      );
      panel.onDidDispose(() => {
        this.panel = undefined;
        this.shownTaskId = undefined;
        this.shownDoctor = false;
        this.allowed = "";
      });
      this.panel = panel;
    } else if (allowed !== this.allowed) {
      this.panel.webview.options = options; // set before the page, so the new page gets them
    }
    this.allowed = allowed;
    this.panel.title = title;
    if (this.panel.webview.html !== html) {
      this.panel.webview.html = html; // setting the same page again would reload it
    }
    if (reveal !== "none") {
      this.panel.reveal(undefined, reveal === "keep");
    }
  }

  dispose(): void {
    this.panel?.dispose();
  }
}
