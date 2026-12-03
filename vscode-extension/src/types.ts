// Shapes of the JSON that `donelog ... --json` prints, and checks for them.
// The CLI is a separate program, so its output is checked before it is used.

export type Status = "todo" | "in_progress" | "done";
export type Verdict = "done" | "in_progress" | "todo" | "not_found";

export interface Task {
  readonly id: number;
  readonly displayId: string;
  readonly title: string;
  readonly summary: string;
  readonly status: Status;
  readonly source: string;
  readonly agent: string | null;
  readonly files: readonly string[];
  readonly tags: readonly string[];
  readonly createdAt: string;
  readonly updatedAt: string;
  readonly completedAt: string | null;
  /** When an AI checked that the done task is really finished (null: not checked). */
  readonly verifiedAt: string | null;
  readonly checkedAt: string | null;
  /** What the AI found in its latest check. Kept when the task goes back to in progress. */
  readonly checkNote: string;
}

export interface TaskList {
  readonly tasks: readonly Task[];
  readonly truncated: boolean;
}

export interface Answer {
  readonly verdict: Verdict;
  readonly explanation: string;
  readonly tasks: readonly Task[];
  readonly droppedIds: readonly string[];
}

export interface DoneResult {
  readonly task: Task;
  readonly alreadyDone: boolean;
}

export interface StatusResult {
  readonly task: Task;
  /** False when the task already had that status. */
  readonly changed: boolean;
  /** The task as it was before, for Undo. Null from older CLIs, which do not send it. */
  readonly before: Task | null;
}

export interface ExportResult {
  readonly path: string;
  readonly count: number;
}

export type ClaudeStatus = "registered" | "already_registered" | "claude_not_found" | "failed";

export interface InitResult {
  readonly root: string;
  readonly registerCommand: string;
  readonly claude: { readonly status: ClaudeStatus; readonly message: string } | null;
}

export const STATUSES: readonly Status[] = ["todo", "in_progress", "done"];
const VERDICTS: readonly Verdict[] = ["done", "in_progress", "todo", "not_found"];
const CLAUDE_STATUSES: readonly ClaudeStatus[] = [
  "registered",
  "already_registered",
  "claude_not_found",
  "failed",
];

/** Thrown when the CLI's JSON does not have the expected shape. */
export class OutputShapeError extends Error {}

type Json = Record<string, unknown>;

function object(value: unknown, what: string): Json {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new OutputShapeError(`${what} is not an object`);
  }
  return value as Json;
}

function string(data: Json, key: string): string {
  const value = data[key];
  if (typeof value !== "string") {
    throw new OutputShapeError(`"${key}" is not a string`);
  }
  return value;
}

function optionalString(data: Json, key: string): string | null {
  const value = data[key];
  if (value === null || value === undefined) {
    return null;
  }
  return string(data, key);
}

function integer(data: Json, key: string): number {
  const value = data[key];
  if (typeof value !== "number" || !Number.isSafeInteger(value)) {
    throw new OutputShapeError(`"${key}" is not an integer`);
  }
  return value;
}

function boolean(data: Json, key: string): boolean {
  const value = data[key];
  if (typeof value !== "boolean") {
    throw new OutputShapeError(`"${key}" is not true or false`);
  }
  return value;
}

function array(data: Json, key: string): readonly unknown[] {
  const value = data[key];
  if (!Array.isArray(value)) {
    throw new OutputShapeError(`"${key}" is not a list`);
  }
  return value;
}

function stringList(data: Json, key: string): readonly string[] {
  return array(data, key).map((item) => {
    if (typeof item !== "string") {
      throw new OutputShapeError(`"${key}" has an item that is not a string`);
    }
    return item;
  });
}

function oneOf<T extends string>(data: Json, key: string, allowed: readonly T[]): T {
  const value = string(data, key);
  if (!(allowed as readonly string[]).includes(value)) {
    throw new OutputShapeError(`"${key}" has an unknown value: ${value}`);
  }
  return value as T;
}

export function parseTask(value: unknown): Task {
  const data = object(value, "task");
  return {
    id: integer(data, "id"),
    displayId: string(data, "display_id"),
    title: string(data, "title"),
    summary: string(data, "summary"),
    status: oneOf(data, "status", STATUSES),
    source: string(data, "source"),
    agent: optionalString(data, "agent"),
    files: stringList(data, "files"),
    tags: stringList(data, "tags"),
    createdAt: string(data, "created_at"),
    updatedAt: string(data, "updated_at"),
    completedAt: optionalString(data, "completed_at"),
    // Older donelog versions do not send these, so they may be missing.
    verifiedAt: optionalString(data, "verified_at"),
    checkedAt: optionalString(data, "checked_at"),
    checkNote: optionalString(data, "check_note") ?? "",
  };
}

export function parseTaskList(value: unknown): TaskList {
  const data = object(value, "result");
  return {
    tasks: array(data, "tasks").map(parseTask),
    truncated: boolean(data, "truncated"),
  };
}

export function parseAnswer(value: unknown): Answer {
  const data = object(value, "answer");
  return {
    verdict: oneOf(data, "verdict", VERDICTS),
    explanation: string(data, "explanation"),
    tasks: array(data, "tasks").map(parseTask),
    droppedIds: stringList(data, "dropped_ids"),
  };
}

/** The answer of `donelog status` and `donelog edit`: the task, whether it changed, and how it was. */
export function parseStatusResult(value: unknown): StatusResult {
  const data = object(value, "result");
  const before = data["before"];
  return {
    task: parseTask(data["task"]),
    changed: boolean(data, "changed"),
    before: before === undefined || before === null ? null : parseTask(before),
  };
}

/** `donelog restore`: how many tasks were put back. */
export function parseRestoreResult(value: unknown): number {
  return integer(object(value, "result"), "restored");
}

/**
 * A task in the JSON shape that the CLI prints (the reverse of parseTask), so
 * that `donelog restore` can write it back exactly as it was.
 */
export function taskToJson(task: Task): Record<string, unknown> {
  return {
    id: task.id,
    display_id: task.displayId,
    title: task.title,
    summary: task.summary,
    status: task.status,
    source: task.source,
    agent: task.agent,
    files: [...task.files],
    tags: [...task.tags],
    created_at: task.createdAt,
    updated_at: task.updatedAt,
    completed_at: task.completedAt,
    verified_at: task.verifiedAt,
    checked_at: task.checkedAt,
    check_note: task.checkNote,
  };
}

/**
 * `donelog status` with several IDs: one result per task. Older CLIs take one ID
 * and send no "results", so their answer becomes a list of one.
 */
export function parseStatusResults(value: unknown): readonly StatusResult[] {
  const data = object(value, "result");
  if (data["results"] === undefined) {
    return [parseStatusResult(data)];
  }
  return array(data, "results").map(parseStatusResult);
}

/** `donelog delete`: the tasks that were deleted. */
export function parseDeleteResult(value: unknown): readonly Task[] {
  return array(object(value, "result"), "deleted").map(parseTask);
}

export function parseExportResult(value: unknown): ExportResult {
  const data = object(value, "result");
  return { path: string(data, "path"), count: integer(data, "count") };
}

export function parseInitResult(value: unknown): InitResult {
  const data = object(value, "result");
  const claude = data["claude"];
  return {
    root: string(data, "root"),
    registerCommand: string(data, "register_command"),
    claude:
      claude === null || claude === undefined
        ? null
        : {
            status: oneOf(object(claude, "claude"), "status", CLAUDE_STATUSES),
            message: string(object(claude, "claude"), "message"),
          },
  };
}

export type CheckState = "ok" | "warning" | "error";
const CHECK_STATES: readonly CheckState[] = ["ok", "warning", "error"];
export type DoctorAction = "init" | "connect" | "install_claude" | "";
const DOCTOR_ACTIONS: readonly DoctorAction[] = ["init", "connect", "install_claude"];

/** One line of `donelog doctor`: what was checked, what was found, how to fix it. */
export interface DoctorCheck {
  /** project, database, config, api, claude_md, claude or connection (newer CLIs may add more). */
  readonly id: string;
  readonly state: CheckState;
  readonly message: string;
  readonly fix: string;
  /** A button the editor can offer. Unknown values (from a newer CLI) become "". */
  readonly action: DoctorAction;
}

export interface DoctorResult {
  readonly version: string;
  readonly errors: number;
  readonly warnings: number;
  readonly checks: readonly DoctorCheck[];
}

export function parseDoctorResult(value: unknown): DoctorResult {
  const data = object(value, "result");
  return {
    version: string(data, "version"),
    errors: integer(data, "errors"),
    warnings: integer(data, "warnings"),
    checks: array(data, "checks").map((item) => {
      const check = object(item, "check");
      return {
        id: string(check, "id"),
        state: oneOf(check, "state", CHECK_STATES),
        message: string(check, "message"),
        fix: string(check, "fix"),
        action: DOCTOR_ACTIONS.find((action) => action === check["action"]) ?? "",
      };
    }),
  };
}
