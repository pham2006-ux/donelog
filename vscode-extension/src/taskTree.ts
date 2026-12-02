// The sidebar: tasks grouped by status.

import * as vscode from "vscode";

import { groupByStatus } from "./grouping";
import { formatLocalTime } from "./html";
import { statusLabels, taskLabels } from "./labels";
import type { Status, Task } from "./types";

export interface GroupNode {
  readonly kind: "group";
  readonly status: Status;
  readonly tasks: readonly Task[];
}

export interface TaskNode {
  readonly kind: "task";
  readonly task: Task;
}

export type TreeNode = GroupNode | TaskNode;

const STATUS_ICONS: Readonly<Record<Status, vscode.ThemeIcon>> = {
  in_progress: new vscode.ThemeIcon("sync", new vscode.ThemeColor("charts.blue")),
  todo: new vscode.ThemeIcon("circle-large-outline", new vscode.ThemeColor("charts.yellow")),
  done: new vscode.ThemeIcon("pass-filled", new vscode.ThemeColor("charts.green")),
};

function tooltip(task: Task): vscode.MarkdownString {
  const labels = taskLabels();
  const text = new vscode.MarkdownString();
  text.appendText(`${task.displayId} ${task.title}\n\n`);
  text.appendText(`${labels.status[task.status]} · ${formatLocalTime(task.updatedAt)}\n\n`);
  if (task.verifiedAt) {
    text.appendText(`${labels.verified} · ${formatLocalTime(task.verifiedAt)}\n\n`);
  }
  if (task.summary.trim()) {
    text.appendText(`${task.summary}\n\n`);
  }
  if (task.checkNote.trim()) {
    text.appendText(`${labels.checkNote}: ${task.checkNote}\n`);
  }
  return text;
}

/** The grey text after the title: "Verified · time" once an AI has checked the task. */
export function taskDescription(task: Task, verifiedLabel: string): string {
  const time = formatLocalTime(task.updatedAt);
  return task.verifiedAt ? `${verifiedLabel} · ${time}` : time;
}

export class TaskTreeProvider implements vscode.TreeDataProvider<TreeNode>, vscode.Disposable {
  private tasks: readonly Task[] = [];
  private readonly changed = new vscode.EventEmitter<TreeNode | undefined>();
  readonly onDidChangeTreeData = this.changed.event;

  setTasks(tasks: readonly Task[]): void {
    this.tasks = tasks;
    this.changed.fire(undefined);
  }

  getChildren(node?: TreeNode): TreeNode[] {
    if (node === undefined) {
      if (this.tasks.length === 0) {
        return []; // the welcome text of the view is shown instead
      }
      return groupByStatus(this.tasks).map((group) => ({ kind: "group", ...group }));
    }
    if (node.kind === "group") {
      return node.tasks.map((task) => ({ kind: "task", task }));
    }
    return [];
  }

  getTreeItem(node: TreeNode): vscode.TreeItem {
    if (node.kind === "group") {
      const item = new vscode.TreeItem(
        statusLabels()[node.status],
        node.tasks.length > 0
          ? vscode.TreeItemCollapsibleState.Expanded
          : vscode.TreeItemCollapsibleState.None,
      );
      item.id = `group:${node.status}`;
      item.description = `(${node.tasks.length})`;
      item.contextValue = "group";
      return item;
    }
    const { task } = node;
    const item = new vscode.TreeItem(`${task.displayId}  ${task.title}`);
    item.id = `task:${task.id}`;
    item.description = taskDescription(task, taskLabels().verified);
    item.tooltip = tooltip(task);
    item.iconPath = STATUS_ICONS[task.status];
    item.contextValue = `task.${task.status}`;
    item.command = {
      command: "donelog.showTask",
      title: vscode.l10n.t("Show Task"),
      arguments: [task.id],
    };
    return item;
  }

  dispose(): void {
    this.changed.dispose();
  }
}
