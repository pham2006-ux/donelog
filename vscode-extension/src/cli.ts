// Runs the donelog CLI with --json and turns its answer into typed values.
// No shell is involved: arguments go straight to the program.

import { type ExecFileException, execFile } from "node:child_process";

import {
  type Answer,
  type DoneResult,
  type ExportResult,
  type InitResult,
  OutputShapeError,
  type Status,
  type StatusResult,
  type Task,
  type TaskList,
  parseAnswer,
  parseDoneResult,
  parseExportResult,
  parseInitResult,
  parseStatusResult,
  parseTask,
  parseTaskList,
} from "./types";

export type ErrorCode =
  | "not_initialized"
  | "not_found"
  | "invalid"
  | "config"
  | "ask_failed"
  | "database"
  | "io"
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

/** Run a program with child_process.execFile (no shell). */
export const nodeExec: Exec = (file, args, options) =>
  new Promise((resolve) => {
    execFile(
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

  add(title: string, status: Status): Promise<Task> {
    return this.run(["add", "--status", status, "--json", "--", title], parseTask);
  }

  done(id: number): Promise<DoneResult> {
    return this.run(["done", "--json", "--", String(id)], parseDoneResult);
  }

  setStatus(id: number, status: Status): Promise<StatusResult> {
    return this.run(["status", "--json", "--", String(id), status], parseStatusResult);
  }

  ask(question: string, signal?: AbortSignal): Promise<Answer> {
    return this.run(["ask", "--json", "--", question], parseAnswer, ASK_TIMEOUT_MS, signal);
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
    return this.run(args, parseInitResult, INIT_TIMEOUT_MS);
  }

  private async run<T>(
    args: readonly string[],
    parse: (data: unknown) => T,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    signal?: AbortSignal,
  ): Promise<T> {
    const result = await this.exec(this.executable, args, {
      cwd: this.cwd,
      timeoutMs,
      ...(signal ? { signal } : {}),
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
