// Entry point: VS Code calls activate() when a folder has .donelog/ or the
// donelog view or a donelog command is opened.

import * as vscode from "vscode";

import { registerCommands } from "./commands";
import { Controller } from "./controller";
import { DetailPanel } from "./panel";
import { TaskTreeProvider } from "./taskTree";

/** Returned to other extensions and to the tests. */
export interface DonelogApi {
  readonly controller: Controller;
  readonly panel: DetailPanel;
  readonly tree: TaskTreeProvider;
}

export function activate(context: vscode.ExtensionContext): DonelogApi {
  const tree = new TaskTreeProvider();
  const treeView = vscode.window.createTreeView("donelog.tasks", {
    treeDataProvider: tree,
    showCollapseAll: true,
  });
  const controller = new Controller(tree, treeView);
  const panel = new DetailPanel();
  context.subscriptions.push(tree, treeView, controller, panel);
  registerCommands(context, controller, panel);
  void controller.refresh();
  return { controller, panel, tree };
}

export function deactivate(): void {
  // Everything is cleaned up through context.subscriptions.
}
