// Runs the donelog CLI with --json and turns its answer into typed values.
// No shell is involved: arguments go straight to the program.

import { type ExecFileException, execFile } from "node:child_process";

import type { RestoreItem } from "./history";
import type { NewTask, TaskChanges } from "./newTask";
import {
  type Answer,
  type DoctorResult,
  type ExportResult,
  type InitResult,
  OutputShapeError,
  type Status,
  type StatusResult,
  type Task,
  type TaskList,
  parseAnswer,
  parseDeleteResult,
  parseDoctorResult,
  parseExportResult,
  parseInitResult,
  parseRestoreResult,
  parseStatusResult,
  parseStatusResults,
  parseTask,
  parseTaskList,
  taskToJson,
} from "./types";

export type ErrorCode =
  | "not_initialized"
  | "not_found"
  | "invalid"
  | "config"
  | "ask_failed"
  | "database"
  | "io"
  | "conflict"
  | "cli_missing"
  | "timeout"
  | "cancelled"
  | "bad_output"
  | "failed";

const CLI_ERROR_CODES: readonly ErrorCode[] = [
  "not_initialized",
  "not_found",
  "invalid",
  "config",
  "ask_failed",
  "database",
  "io",
  "conflict",
];

export class DonelogError extends Error {
  constructor(
    readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "DonelogError";
  }
}

export interface ExecOptions {
  readonly cwd: string;
  readonly timeoutMs: number;
  readonly signal?: AbortSignal;
  /** Text for the program's standard input (as UTF-8). */
  readonly input?: string;
}

export interface ExecResult {
  readonly stdout: string;
  readonly stderr: string;
  /** Set when the program did not run to the end. */
  readonly failure?: "cancelled" | "timeout" | "notFound" | "startFailed";
  readonly failureDetail?: string;
}

export type Exec = (file: string, args: readonly string[], options: ExecOptions) => Promise<ExecResult>;

const MAX_OUTPUT_BYTES = 16 * 1024 * 1024;
export const DEFAULT_TIMEOUT_MS = 30_000;
export const INIT_TIMEOUT_MS = 120_000;
export const ASK_TIMEOUT_MS = 300_000;
/** `claude mcp get` runs of up to 30 s (at the same time), plus the other checks. */
export const DOCTOR_TIMEOUT_MS = 90_000;

/** Run a program with child_process.execFile (no shell). */
export const nodeExec: Exec = (file, args, options) =>
  new Promise((resolve) => {
    const child = execFile(
      file,
      [...args],
      {
        cwd: options.cwd,
        timeout: options.timeoutMs,
        maxBuffer: MAX_OUTPUT_BYTES,
        windowsHide: true,
        encoding: "utf8",
        ...(options.signal ? { signal: options.signal } : {}),
      },
      (error: ExecFileException | null, stdout: string, stderr: string) => {
        if (!error) {
          resolve({ stdout, stderr });
        } else if (error.name === "AbortError") {
          resolve({ stdout, stderr, failure: "cancelled" });
        } else if (error.code === "ENOENT") {
          resolve({ stdout, stderr, failure: "notFound", failureDetail: error.message });
        } else if (typeof error.code === "string") {
          resolve({ stdout, stderr, failure: "startFailed", failureDetail: error.message });
        } else if (error.killed) {
          resolve({ stdout, stderr, failure: "timeout" });
        } else {
          resolve({ stdout, stderr }); // a normal non-zero exit: the JSON says why
        }
      },
    );
    if (options.input !== undefined) {
      // If the program ends before reading everything, writing fails with EPIPE.
      // The callback above reports how it ended, so this error adds nothing.
      child.stdin?.on("error", () => undefined);
      child.stdin?.end(options.input, "utf8");
    }
  });

interface Envelope {
  readonly ok: boolean;
  readonly data?: unknown;
  readonly error?: { readonly code?: unknown; readonly message?: unknown };
}

function lastJsonLine(stdout: string): Envelope | undefined {
  const lines = stdout.split(/\r?\n/).filter((line) => line.trim() !== "");
  const last = lines.at(-1);
  if (last === undefined) {
    return undefined;
  }
  try {
    const value: unknown = JSON.parse(last);
    if (typeof value === "object" && value !== null && typeof (value as Envelope).ok === "boolean") {
      return value as Envelope;
    }
  } catch {
    // not JSON: handled below
  }
  return undefined;
}

function tail(text: string, limit = 400): string {
  const trimmed = text.trim();
  return trimmed.length <= limit ? trimmed : `...${trimmed.slice(-limit)}`;
}

function errorFromEnvelope(envelope: Envelope): DonelogError {
  const code = envelope.error?.code;
  const message = envelope.error?.message;
  const known = CLI_ERROR_CODES.find((item) => item === code);
  return new DonelogError(known ?? "failed", typeof message === "string" ? message : "Unknown error");
}

/**
 * Arguments of `donelog edit` for the changed fields only; the others keep what
 * the task has now. Values go as "--name=value", so text starting with "-" is not
 * read as an option, and an empty summary clears it.
 */
export function editArgs(changes: TaskChanges): string[] {
  const args = ["edit", "--json"];
  if (changes.title !== undefined) {
    args.push(`--title=${changes.title}`);
  }
  if (changes.status !== undefined) {
    args.push("--status", changes.status);
  }
  if (changes.summary !== undefined) {
    args.push(`--summary=${changes.summary}`);
  }
  if (changes.files !== undefined) {
    args.push(...(changes.files.length > 0 ? changes.files.map((file) => `--file=${file}`) : ["--no-files"]));
  }
  if (changes.tags !== undefined) {
    args.push(...(changes.tags.length > 0 ? changes.tags.map((tag) => `--tag=${tag}`) : ["--no-tags"]));
  }
  return args;
}

export class DonelogCli {
  constructor(
    readonly executable: string,
    readonly cwd: string,
    private readonly exec: Exec = nodeExec,
  ) {}

  list(): Promise<TaskList> {
    return this.run(["list", "--limit", "0", "--json"], parseTaskList);
  }

  search(words: readonly string[]): Promise<TaskList> {
    return this.run(["search", "--limit", "0", "--json", "--", ...words], parseTaskList);
  }

  show(id: number): Promise<Task> {
    return this.run(["show", "--json", "--", String(id)], parseTask);
  }

  add(task: NewTask): Promise<Task> {
    // "--summary=..." keeps text that starts with "-" (such as "- Added X") from looking like an option.
    const args = ["add", "--status", task.status, "--json"];
    if (task.summary !== "") {
      args.push(`--summary=${task.summary}`);
    }
    args.push(...task.files.map((file) => `--file=${file}`), ...task.tags.map((tag) => `--tag=${tag}`));
    return this.run([...args, "--", task.title], parseTask);
  }

  /** Change the given fields of task `id`. */
  edit(id: number, changes: TaskChanges): Promise<StatusResult> {
    return this.run([...editArgs(changes), "--", String(id)], parseStatusResult);
  }

  /** Delete tasks for good. The person has already confirmed it in the editor. */
  deleteTasks(ids: readonly number[]): Promise<readonly Task[]> {
    return this.run(["delete", "--json", "--yes", "--", ...ids.map(String)], parseDeleteResult);
  }

  /**
   * Put tasks back exactly as they were (Undo and Redo): all of them, or none.
   * Fails with "conflict" when a task does not look like `expected` any more.
   */
  restore(items: readonly RestoreItem[]): Promise<number> {
    const changes = items.map((item) => ({
      id: item.id,
      expected: item.expected === null ? null : taskToJson(item.expected),
      task: item.task === null ? null : taskToJson(item.task),
    }));
    return this.run(["restore", "--json"], parseRestoreResult, { input: JSON.stringify({ changes }) });
  }

  /** Give several tasks the same status in one run (all or nothing). */
  setStatus(ids: readonly number[], status: Status): Promise<readonly StatusResult[]> {
    return this.run(["status", "--json", "--", ...ids.map(String), status], parseStatusResults);
  }

  ask(question: string, signal?: AbortSignal): Promise<Answer> {
    return this.run(["ask", "--json", "--", question], parseAnswer, {
      timeoutMs: ASK_TIMEOUT_MS,
      ...(signal ? { signal } : {}),
    });
  }

  exportMarkdown(target: string): Promise<ExportResult> {
    return this.run(
      ["export", "--format", "md", "--output", target, "--json"],
      parseExportResult,
    );
  }

  init(options: { readonly addClaudeMd: boolean; readonly connectClaude: boolean }): Promise<InitResult> {
    const args = ["init", "--json"];
    if (options.addClaudeMd) {
      args.push("--yes");
    }
    if (options.connectClaude) {
      args.push("--connect-claude");
    }
    return this.run(args, parseInitResult, { timeoutMs: INIT_TIMEOUT_MS });
  }

  /** `donelog doctor`. It asks Claude Code about the connection, so it can take a while. */
  doctor(): Promise<DoctorResult> {
    return this.run(["doctor", "--json"], parseDoctorResult, { timeoutMs: DOCTOR_TIMEOUT_MS });
  }

  private async run<T>(
    args: readonly string[],
    parse: (data: unknown) => T,
    options: { readonly timeoutMs?: number; readonly signal?: AbortSignal; readonly input?: string } = {},
  ): Promise<T> {
    const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    const result = await this.exec(this.executable, args, {
      cwd: this.cwd,
      timeoutMs,
      ...(options.signal ? { signal: options.signal } : {}),
      ...(options.input !== undefined ? { input: options.input } : {}),
    });
    switch (result.failure) {
      case "cancelled":
        throw new DonelogError("cancelled", "Cancelled.");
      case "timeout":
        throw new DonelogError("timeout", `donelog did not finish within ${timeoutMs / 1000} s.`);
      case "notFound":
        throw new DonelogError("cli_missing", result.failureDetail ?? "donelog was not found.");
      case "startFailed":
        throw new DonelogError("failed", result.failureDetail ?? "donelog could not start.");
      default:
        break;
    }
    const envelope = lastJsonLine(result.stdout);
    if (envelope === undefined) {
      const details = tail(result.stderr) || tail(result.stdout) || "no output";
      throw new DonelogError("bad_output", details);
    }
    if (!envelope.ok) {
      throw errorFromEnvelope(envelope);
    }
    try {
      return parse(envelope.data);
    } catch (error: unknown) {
      if (error instanceof OutputShapeError) {
        throw new DonelogError("bad_output", error.message);
      }
      throw error;
    }
  }
}
