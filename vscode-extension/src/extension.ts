// Entry point: VS Code calls activate() when a folder has .donelog/ or the
// donelog view or a donelog command is opened.

import * as vscode from "vscode";

import { registerCommands } from "./commands";
import { Controller } from "./controller";
import { DetailPanel } from "./panel";
import { TaskForms } from "./taskForm";
import { TaskDragAndDrop, TaskTreeProvider } from "./taskTree";

/** Returned to other extensions and to the tests. */
export interface DonelogApi {
  readonly controller: Controller;
  readonly panel: DetailPanel;
  readonly forms: TaskForms;
  readonly tree: TaskTreeProvider;
  readonly dragAndDrop: TaskDragAndDrop;
}

export function activate(context: vscode.ExtensionContext): DonelogApi {
  const tree = new TaskTreeProvider();
  const dragAndDrop = new TaskDragAndDrop((ids, status) =>
    vscode.commands.executeCommand("donelog.moveTasks", ids, status),
  );
  const treeView = vscode.window.createTreeView("donelog.tasks", {
    treeDataProvider: tree,
    showCollapseAll: true,
    // Click, Shift+click and Ctrl+click select several tasks, as in Windows Explorer.
    canSelectMany: true,
    dragAndDropController: dragAndDrop,
  });
  const controller = new Controller(tree, treeView);
  const panel = new DetailPanel();
  const forms = new TaskForms(controller, (task) => panel.showTask(task));
  context.subscriptions.push(
    tree,
    treeView,
    controller,
    panel,
    forms,
    controller.onDidRefresh(() => panel.update((id) => controller.findTask(id))),
  );
  registerCommands(context, controller, panel, forms, () => treeView.selection);
  void controller.refresh();
  return { controller, panel, forms, tree, dragAndDrop };
}

export function deactivate(): void {
  // Everything is cleaned up through context.subscriptions.
}
