// One editor tab that shows a task or an AI answer.

import * as vscode from "vscode";

import { renderAnswerPage, renderTaskPage } from "./html";
import { answerLabels, taskLabels } from "./labels";
import type { Answer, Task } from "./types";

export class DetailPanel implements vscode.Disposable {
  private panel: vscode.WebviewPanel | undefined;

  /** The HTML on screen now (used by the tests). */
  get html(): string | undefined {
    return this.panel?.webview.html;
  }

  showTask(task: Task): void {
    this.show(`donelog: ${task.displayId}`, renderTaskPage(task, taskLabels()));
  }

  showAnswer(question: string, answer: Answer): void {
    this.show(`donelog: ${vscode.l10n.t("Answer")}`, renderAnswerPage(question, answer, answerLabels()));
  }

  private show(title: string, html: string): void {
    if (this.panel === undefined) {
      const panel = vscode.window.createWebviewPanel("donelog.detail", title, vscode.ViewColumn.Active, {
        enableScripts: false,
        enableCommandUris: ["donelog.showTask"],
        localResourceRoots: [],
      });
      panel.onDidDispose(() => {
        this.panel = undefined;
      });
      this.panel = panel;
    }
    this.panel.title = title;
    this.panel.webview.html = html;
    this.panel.reveal(undefined, false);
  }

  dispose(): void {
    this.panel?.dispose();
  }
}
