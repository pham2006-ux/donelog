// Keeps the sidebar in step with the task log: finds the CLI and the folder,
// loads the tasks, watches .donelog/ for changes, and runs task operations.

import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

import * as vscode from "vscode";

import { DonelogCli, DonelogError, type Exec, nodeExec } from "./cli";
import { type Resolution, type SearchEnvironment, resolveDonelog } from "./executable";
import { describeError, invalidSettingMessage } from "./labels";
import type { TaskTreeProvider, TreeNode } from "./taskTree";
import type { Answer, DoneResult, ExportResult, InitResult, Status, StatusResult, Task } from "./types";

export type ViewState = "noFolder" | "cliMissing" | "notInitialized" | "empty" | "ready" | "error";

const REFRESH_DELAY_MS = 300;

function isExecutableFile(file: string): boolean {
  try {
    if (!fs.statSync(file).isFile()) {
      return false;
    }
    if (process.platform !== "win32") {
      fs.accessSync(file, fs.constants.X_OK);
    }
    return true;
  } catch {
    return false;
  }
}

export function searchEnvironment(): SearchEnvironment {
  return {
    pathVariable: process.env["PATH"] ?? "",
    platform: process.platform,
    homeDir: os.homedir(),
    excludedFolders: (vscode.workspace.workspaceFolders ?? []).map((folder) => folder.uri.fsPath),
    isExecutableFile,
  };
}

/** The folder whose tasks are shown: the first one with .donelog/, else the first one. */
export function pickFolder(): vscode.WorkspaceFolder | undefined {
  const folders = (vscode.workspace.workspaceFolders ?? []).filter((folder) => folder.uri.scheme === "file");
  return (
    folders.find((folder) => fs.existsSync(path.join(folder.uri.fsPath, ".donelog"))) ?? folders[0]
  );
}

/** `donelog.path` from the user settings only. A workspace cannot choose the program to run. */
function configuredPath(): string {
  const value = vscode.workspace.getConfiguration("donelog").inspect<string>("path")?.globalValue;
  return typeof value === "string" ? value : "";
}

export class Controller implements vscode.Disposable {
  private currentState: ViewState = "noFolder";
  private currentTasks: readonly Task[] = [];
  private generation = 0;
  private latestRefresh: Promise<ViewState> = Promise.resolve("noFolder");
  private refreshTimer: NodeJS.Timeout | undefined;
  private watcher: vscode.FileSystemWatcher | undefined;
  private watchedFolder: string | undefined;
  private readonly stateChanged = new vscode.EventEmitter<ViewState>();
  private readonly disposables: vscode.Disposable[] = [];

  /** Fires after every refresh, with the new state. */
  readonly onDidRefresh = this.stateChanged.event;

  constructor(
    private readonly tree: TaskTreeProvider,
    private readonly treeView: vscode.TreeView<TreeNode>,
    private readonly exec: Exec = nodeExec,
  ) {
    this.disposables.push(
      this.stateChanged,
      vscode.workspace.onDidChangeConfiguration((event) => {
        if (event.affectsConfiguration("donelog.path")) {
          this.scheduleRefresh();
        }
      }),
      vscode.workspace.onDidChangeWorkspaceFolders(() => this.scheduleRefresh()),
      vscode.window.onDidChangeWindowState((window) => {
        if (window.focused) {
          this.scheduleRefresh(); // catches changes the file watcher missed
        }
      }),
    );
  }

  get state(): ViewState {
    return this.currentState;
  }

  get tasks(): readonly Task[] {
    return this.currentTasks;
  }

  folder(): vscode.WorkspaceFolder | undefined {
    return pickFolder();
  }

  resolve(): Resolution {
    return resolveDonelog(configuredPath(), searchEnvironment());
  }

  /** A CLI for the current folder, or an error saying what is missing. */
  cli(): DonelogCli {
    const folder = this.folder();
    if (folder === undefined) {
      throw new Error(vscode.l10n.t("Open a folder first."));
    }
    const resolution = this.resolve();
    if (resolution.kind !== "found") {
      throw new DonelogError("cli_missing", "donelog was not found.");
    }
    return new DonelogCli(resolution.path, folder.uri.fsPath, this.exec);
  }

  scheduleRefresh(delayMs = REFRESH_DELAY_MS): void {
    clearTimeout(this.refreshTimer);
    this.refreshTimer = setTimeout(() => {
      void this.refresh();
    }, delayMs);
  }

  /**
   * Reload the tasks. When several reloads overlap, only the newest one updates
   * the view, and every caller gets the state of that newest reload.
   */
  refresh(): Promise<ViewState> {
    const generation = ++this.generation;
    const run = this.load(generation)
      .catch((error: unknown) => this.apply(generation, "error", [], describeError(error)))
      .then((state) => (generation === this.generation ? state : this.latestRefresh));
    this.latestRefresh = run;
    return run;
  }

  private async load(generation: number): Promise<ViewState> {
    const folder = this.folder();
    this.watch(folder);
    if (folder === undefined) {
      return this.apply(generation, "noFolder");
    }
    const resolution = this.resolve();
    if (resolution.kind === "invalidSetting") {
      return this.apply(generation, "cliMissing", [], invalidSettingMessage(resolution.reason));
    }
    if (resolution.kind === "missing") {
      return this.apply(generation, "cliMissing");
    }
    try {
      const list = await new DonelogCli(resolution.path, folder.uri.fsPath, this.exec).list();
      return this.apply(generation, list.tasks.length > 0 ? "ready" : "empty", list.tasks);
    } catch (error: unknown) {
      if (error instanceof DonelogError && error.code === "not_initialized") {
        return this.apply(generation, "notInitialized");
      }
      if (error instanceof DonelogError && error.code === "cli_missing") {
        return this.apply(generation, "cliMissing");
      }
      return this.apply(generation, "error", [], describeError(error));
    }
  }

  private apply(
    generation: number,
    state: ViewState,
    tasks: readonly Task[] = [],
    message?: string,
  ): ViewState {
    if (generation !== this.generation) {
      return this.currentState; // a newer refresh has started; its result wins
    }
    this.currentState = state;
    this.currentTasks = tasks;
    this.tree.setTasks(tasks);
    this.treeView.message = message ?? ""; // an empty message hides it
    void vscode.commands.executeCommand("setContext", "donelog.state", state);
    void vscode.commands.executeCommand("setContext", "donelog.ready", state === "ready" || state === "empty");
    this.stateChanged.fire(state);
    return state;
  }

  private watch(folder: vscode.WorkspaceFolder | undefined): void {
    const key = folder?.uri.toString();
    if (key === this.watchedFolder) {
      return;
    }
    this.watcher?.dispose();
    this.watcher = undefined;
    this.watchedFolder = key;
    if (folder === undefined) {
      return;
    }
    // Only the database file itself: it changes when a task is written. SQLite also
    // creates and deletes -wal/-shm files on every read, including our own `list`,
    // so watching the whole folder would reload forever.
    const watcher = vscode.workspace.createFileSystemWatcher(
      new vscode.RelativePattern(folder, ".donelog/donelog.db"),
    );
    const onChange = (): void => this.scheduleRefresh();
    watcher.onDidChange(onChange);
    watcher.onDidCreate(onChange);
    watcher.onDidDelete(onChange);
    this.watcher = watcher;
  }

  findTask(id: number): Task | undefined {
    return this.currentTasks.find((task) => task.id === id);
  }

  async search(words: readonly string[]): Promise<readonly Task[]> {
    return (await this.cli().search(words)).tasks;
  }

  async show(id: number): Promise<Task> {
    return this.findTask(id) ?? (await this.cli().show(id));
  }

  async add(title: string, status: Status): Promise<Task> {
    const task = await this.cli().add(title, status);
    await this.refresh();
    return task;
  }

  async markDone(id: number): Promise<DoneResult> {
    const result = await this.cli().done(id);
    await this.refresh();
    return result;
  }

  async setStatus(id: number, status: Status): Promise<StatusResult> {
    const result = await this.cli().setStatus(id, status);
    await this.refresh();
    return result;
  }

  ask(question: string, signal?: AbortSignal): Promise<Answer> {
    return this.cli().ask(question, signal);
  }

  exportMarkdown(target: string): Promise<ExportResult> {
    return this.cli().exportMarkdown(target);
  }

  async initialize(options: { readonly addClaudeMd: boolean; readonly connectClaude: boolean }): Promise<InitResult> {
    const result = await this.cli().init(options);
    await this.refresh();
    return result;
  }

  dispose(): void {
    clearTimeout(this.refreshTimer);
    this.watcher?.dispose();
    for (const disposable of this.disposables) {
      disposable.dispose();
    }
  }
}
