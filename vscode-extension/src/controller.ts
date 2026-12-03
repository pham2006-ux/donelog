// Keeps the sidebar in step with the task log: finds the CLI and the folder,
// loads the tasks, watches .donelog/ for changes, and runs task operations.

import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

import * as vscode from "vscode";

import { DonelogCli, DonelogError, type Exec, nodeExec } from "./cli";
import { type Resolution, type SearchEnvironment, resolveDonelog } from "./executable";
import { findProjectRoot } from "./files";
import { putFirst, withoutIds } from "./grouping";
import {
  type Direction,
  type RestoreItem,
  type TaskChange,
  UndoHistory,
  applyRestore,
  restoreItems,
} from "./history";
import { type StepKind, describeError, invalidSettingMessage, stepLabel } from "./labels";
import type { NewTask, TaskChanges } from "./newTask";
import type { TaskTreeProvider, TreeNode } from "./taskTree";
import type {
  Answer,
  DoctorResult,
  DoneResult,
  ExportResult,
  InitResult,
  Status,
  StatusResult,
  Task,
} from "./types";

export type ViewState = "noFolder" | "cliMissing" | "notInitialized" | "empty" | "ready" | "error";

/** What Undo or Redo did. */
export interface HistoryOutcome {
  /** Such as "deleting T-0003". */
  readonly label: string;
  /** What was written back. `task: null` means the task was removed. */
  readonly items: readonly RestoreItem[];
}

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
  private readonly history = new UndoHistory();
  private writes: Promise<unknown> = Promise.resolve();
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
      vscode.workspace.onDidChangeWorkspaceFolders(() => {
        this.history.clear(); // the steps may belong to a folder that is gone
        this.scheduleRefresh();
      }),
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

  /** The folder that holds .donelog/ (the open folder or a parent), for task file paths. */
  projectRoot(): string | undefined {
    const folder = this.folder();
    return folder === undefined ? undefined : findProjectRoot(folder.uri.fsPath, fs.existsSync);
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
    this.history.clear(); // the steps belong to the other folder's task log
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
    // A new or deleted database is another task log: the old steps do not fit it.
    const onNewDatabase = (): void => {
      this.history.clear();
      this.scheduleRefresh();
    };
    watcher.onDidChange(onChange);
    watcher.onDidCreate(onNewDatabase);
    watcher.onDidDelete(onNewDatabase);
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

  /**
   * Show a change at once, without waiting for another CLI run (each takes about
   * 0.5 s on Windows). The reload started next reads the task log after the change
   * was written, so it replaces this guess with the stored state a moment later.
   * It also makes any older reload, which may have read the log before the change,
   * too old to be shown.
   */
  private showChange(change: (tasks: readonly Task[]) => readonly Task[]): void {
    const tasks = change(this.currentTasks);
    this.apply(this.generation, tasks.length > 0 ? "ready" : "empty", tasks);
    void this.refresh();
  }

  /**
   * Run the person's changes and Undo/Redo one at a time, in the order they were
   * asked for. Pressing Undo while a delete is still running must undo that
   * delete, not the step before it; and Undo twice must undo two steps.
   */
  private inOrder<T>(work: () => Promise<T>): Promise<T> {
    const run = this.writes.then(work);
    this.writes = run.catch(() => undefined);
    return run;
  }

  /** Remember a step for Undo. `tasks` name it, such as "deleting T-0003". */
  private record(cli: DonelogCli, kind: StepKind, tasks: readonly Task[], changes: readonly TaskChange[]): void {
    this.history.record({ label: stepLabel(kind, tasks), folder: cli.cwd, changes });
  }

  /** Changes that can be undone: older CLIs send no "before", so their changes cannot. */
  private static undoable(results: readonly StatusResult[]): TaskChange[] {
    return results.flatMap((result) =>
      result.changed && result.before !== null ? [{ id: result.task.id, before: result.before, after: result.task }] : [],
    );
  }

  add(newTask: NewTask): Promise<Task> {
    return this.inOrder(async () => {
      const cli = this.cli();
      const task = await cli.add(newTask);
      this.record(cli, "add", [task], [{ id: task.id, before: null, after: task }]);
      this.showChange((tasks) => putFirst(tasks, [task]));
      return task;
    });
  }

  edit(id: number, changes: TaskChanges): Promise<StatusResult> {
    return this.inOrder(async () => {
      const cli = this.cli();
      const result = await cli.edit(id, changes);
      if (result.changed) {
        this.record(cli, "edit", [result.task], Controller.undoable([result]));
        this.showChange((tasks) => putFirst(tasks, [result.task]));
      }
      return result;
    });
  }

  /** `donelog status ID done`, not `donelog done`: only the first sends "before", which Undo needs. */
  async markDone(id: number): Promise<DoneResult> {
    const [result] = await this.setStatus([id], "done");
    if (result === undefined) {
      throw new DonelogError("bad_output", "donelog status sent no result.");
    }
    return { task: result.task, alreadyDone: !result.changed };
  }

  /** Give one or more tasks the same status. Nothing changes if one ID is missing. */
  setStatus(ids: readonly number[], status: Status): Promise<readonly StatusResult[]> {
    return this.inOrder(async () => {
      const cli = this.cli();
      const results = await cli.setStatus(ids, status);
      const changed = results.filter((result) => result.changed).map((result) => result.task);
      if (changed.length > 0) {
        this.record(cli, "status", changed, Controller.undoable(results));
        this.showChange((tasks) => putFirst(tasks, changed));
      }
      return results;
    });
  }

  /** Delete tasks for good. The caller must have asked the person first. */
  deleteTasks(ids: readonly number[]): Promise<readonly Task[]> {
    return this.inOrder(async () => {
      const cli = this.cli();
      const deleted = await cli.deleteTasks(ids).catch((error: unknown) => {
        if (error instanceof DonelogError && error.code === "not_found") {
          void this.refresh(); // the list was out of date: one of the tasks is already gone
        }
        throw error;
      });
      const removed = deleted.map((task) => ({ id: task.id, before: task, after: null }));
      this.record(cli, "delete", deleted, removed);
      this.showChange((tasks) => withoutIds(tasks, deleted.map((task) => task.id)));
      return deleted;
    });
  }

  /** Undo the person's latest step in this window. Undefined when there is nothing to undo. */
  undo(): Promise<HistoryOutcome | undefined> {
    return this.inOrder(() => this.applyStep("undo"));
  }

  /** Redo the step that was undone last. Undefined when there is nothing to redo. */
  redo(): Promise<HistoryOutcome | undefined> {
    return this.inOrder(() => this.applyStep("redo"));
  }

  private async applyStep(direction: Direction): Promise<HistoryOutcome | undefined> {
    const step = this.history.next(direction);
    if (step === undefined) {
      return undefined;
    }
    const cli = this.cli();
    if (step.folder !== cli.cwd) {
      // The steps were made in another folder's task log; never write them here.
      this.history.clear();
      return undefined;
    }
    const items = restoreItems(step, direction);
    try {
      await cli.restore(items);
    } catch (error: unknown) {
      if (error instanceof DonelogError && error.code === "conflict") {
        this.history.forget(step); // it would fail again every time
        void this.refresh(); // show what the tasks look like now
      }
      throw error;
    }
    this.history.moved(step, direction);
    this.showChange((tasks) => applyRestore(tasks, items));
    return { label: step.label, items };
  }

  ask(question: string, signal?: AbortSignal): Promise<Answer> {
    return this.cli().ask(question, signal);
  }

  doctor(): Promise<DoctorResult> {
    return this.cli().doctor();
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
