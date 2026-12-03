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

/** The tree's own drag data. VS Code also uses this name for drags inside the tree. */
export const TASK_DRAG_MIME = "application/vnd.code.tree.donelog.tasks";

function isTaskNode(value: unknown): value is TaskNode {
  return (
    typeof value === "object" &&
    value !== null &&
    (value as TaskNode).kind === "task" &&
    typeof (value as TaskNode).task?.id === "number"
  );
}

/** Where dropped tasks go: the status of the group, or of the task, they were dropped on. */
export function dropStatus(target: TreeNode | undefined): Status | undefined {
  if (target === undefined) {
    return undefined; // the empty space under the tree
  }
  return target.kind === "group" ? target.status : target.task.status;
}

/** The IDs of the dragged tasks that really change: groups and tasks already there are left out. */
export function idsToMove(dragged: readonly unknown[], status: Status): number[] {
  const ids = dragged.filter(isTaskNode).filter((node) => node.task.status !== status).map((node) => node.task.id);
  return [...new Set(ids)];
}

/**
 * Drag tasks onto a status group (or onto a task in it) to give them that status,
 * like moving files between folders.
 */
export class TaskDragAndDrop implements vscode.TreeDragAndDropController<TreeNode> {
  readonly dragMimeTypes = [TASK_DRAG_MIME];
  readonly dropMimeTypes = [TASK_DRAG_MIME];

  constructor(private readonly move: (ids: readonly number[], status: Status) => Thenable<unknown>) {}

  handleDrag(source: readonly TreeNode[], data: vscode.DataTransfer): void {
    const tasks = source.filter(isTaskNode);
    if (tasks.length > 0) {
      data.set(TASK_DRAG_MIME, new vscode.DataTransferItem(tasks));
    }
  }

  async handleDrop(target: TreeNode | undefined, data: vscode.DataTransfer): Promise<void> {
    const status = dropStatus(target);
    const dragged: unknown = data.get(TASK_DRAG_MIME)?.value;
    if (status === undefined || !Array.isArray(dragged)) {
      return;
    }
    const ids = idsToMove(dragged, status);
    if (ids.length > 0) {
      await this.move(ids, status);
    }
  }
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
      // Keep the focus in the list, so Delete and F2 work on the clicked task.
      arguments: [task.id, { keepFocus: true }],
    };
    return item;
  }

  dispose(): void {
    this.changed.dispose();
  }
}
