// What a person fills in when adding or editing a task by hand, and how those
// answers are checked. The form runs in a webview, so everything it sends is
// checked here again.

import { t } from "./labels";
import { STATUSES, type Status } from "./types";

export const TITLE_MAX_LENGTH = 60;
export const SUMMARY_MAX_LENGTH = 5000;
export const MAX_FILES = 50;
export const MAX_TAGS = 20;
export const ITEM_MAX_LENGTH = 300;

export interface NewTask {
  readonly title: string;
  readonly status: Status;
  /** What was done or what to do. Can have several lines. */
  readonly summary: string;
  readonly files: readonly string[];
  readonly tags: readonly string[];
}

/** The fields an edit changes. A missing field keeps what the task has now. */
export type TaskChanges = Partial<NewTask>;

/** The text in the form's boxes, as the form shows it (files one per line, tags with commas). */
export interface FormText {
  readonly title: string;
  readonly status: string;
  readonly summary: string;
  readonly files: string;
  readonly tags: string;
}

type Parsed<T> = { readonly ok: true; readonly value: T } | { readonly ok: false; readonly error: string };
export type ParsedNewTask = { readonly ok: true; readonly task: NewTask } | { readonly ok: false; readonly error: string };
export type ParsedChanges =
  | { readonly ok: true; readonly changes: TaskChanges }
  | { readonly ok: false; readonly error: string };

/** Characters as Python counts them (an emoji is one, not two). */
export function length(text: string): number {
  return [...text].length;
}

export function titleLength(title: string): number {
  return length(title.trim());
}

export function validateTitle(title: string): string | undefined {
  const count = titleLength(title);
  if (count === 0) {
    return t("Enter a title.");
  }
  if (count > TITLE_MAX_LENGTH) {
    return t("The title has {0} characters. Use {1} or fewer.", count, TITLE_MAX_LENGTH);
  }
  return undefined;
}

/** Items split by `separator`, trimmed, without empty or repeated ones. */
export function splitItems(text: string, separator: RegExp): string[] {
  const items = text
    .split(separator)
    .map((item) => item.trim())
    .filter((item) => item !== "");
  return [...new Set(items)];
}

/** A null character cannot be passed to a program, and nobody types one on purpose. */
function clean(text: string): string {
  return text.replace(/\0/g, "").replace(/\r\n?/g, "\n");
}

function ok<T>(value: T): Parsed<T> {
  return { ok: true, value };
}

function fail<T>(error: string): Parsed<T> {
  return { ok: false, error };
}

function parseTitle(text: string): Parsed<string> {
  const error = validateTitle(clean(text));
  return error === undefined ? ok(clean(text).trim()) : fail(error);
}

function parseStatus(text: string): Parsed<Status> {
  const chosen = STATUSES.find((item) => item === text);
  return chosen === undefined ? fail(t("Choose a status.")) : ok(chosen);
}

function parseSummary(text: string): Parsed<string> {
  const details = clean(text).trim();
  if (length(details) > SUMMARY_MAX_LENGTH) {
    return fail(t("The details have {0} characters. Use {1} or fewer.", length(details), SUMMARY_MAX_LENGTH));
  }
  return ok(details);
}

function checkItems(items: readonly string[]): string | undefined {
  return items.some((item) => length(item) > ITEM_MAX_LENGTH)
    ? t("A file name or tag is too long. Use {0} characters or fewer for each.", ITEM_MAX_LENGTH)
    : undefined;
}

function parseFiles(text: string): Parsed<readonly string[]> {
  const files = splitItems(clean(text), /\n/);
  if (files.length > MAX_FILES) {
    return fail(t("Enter {0} files or fewer.", MAX_FILES));
  }
  const error = checkItems(files);
  return error === undefined ? ok(files) : fail(error);
}

function parseTags(text: string): Parsed<readonly string[]> {
  // Japanese keyboards type "、" or "，" for a comma, so those split tags too.
  const tags = splitItems(clean(text), /[,、，\n]/);
  if (tags.length > MAX_TAGS) {
    return fail(t("Enter {0} tags or fewer.", MAX_TAGS));
  }
  const error = checkItems(tags);
  return error === undefined ? ok(tags) : fail(error);
}

/** The form's boxes from a message, or undefined when the message is not a form. */
function formText(message: unknown): FormText | undefined {
  if (typeof message !== "object" || message === null) {
    return undefined;
  }
  const { title, status, summary, files, tags } = message as Record<string, unknown>;
  if (typeof title !== "string" || typeof summary !== "string" || typeof files !== "string" || typeof tags !== "string") {
    return undefined;
  }
  return { title, status: typeof status === "string" ? status : "", summary, files, tags };
}

const UNEXPECTED = (): string => t("The form sent something unexpected. Close it and try again.");

/** Check what the Add Task form sent. Files are one per line; tags are split by commas. */
export function parseNewTask(message: unknown): ParsedNewTask {
  const text = formText(message);
  if (text === undefined) {
    return { ok: false, error: UNEXPECTED() };
  }
  const title = parseTitle(text.title);
  if (!title.ok) {
    return title;
  }
  const status = parseStatus(text.status);
  if (!status.ok) {
    return status;
  }
  const summary = parseSummary(text.summary);
  if (!summary.ok) {
    return summary;
  }
  const files = parseFiles(text.files);
  if (!files.ok) {
    return files;
  }
  const tags = parseTags(text.tags);
  if (!tags.ok) {
    return tags;
  }
  return {
    ok: true,
    task: { title: title.value, status: status.value, summary: summary.value, files: files.value, tags: tags.value },
  };
}

/** The boxes of the edit form for a task: what the person sees when it opens. */
export function formTextOf(task: NewTask): FormText {
  return {
    title: task.title,
    status: task.status,
    summary: task.summary,
    files: task.files.join("\n"),
    tags: task.tags.join(", "),
  };
}

/**
 * Check what the edit form sent, and keep only the boxes the person changed.
 * Unchanged boxes are not sent, so they keep what an AI may have written while
 * the form was open, and they are not checked (an AI may write longer text).
 */
export function parseTaskChanges(message: unknown, shown: FormText): ParsedChanges {
  const text = formText(message);
  if (text === undefined) {
    return { ok: false, error: UNEXPECTED() };
  }
  const changed = (key: keyof FormText): boolean => clean(text[key]) !== clean(shown[key]);
  const parts: Array<[keyof NewTask, Parsed<unknown>]> = [];
  if (changed("title")) {
    parts.push(["title", parseTitle(text.title)]);
  }
  if (changed("status")) {
    parts.push(["status", parseStatus(text.status)]);
  }
  if (changed("summary")) {
    parts.push(["summary", parseSummary(text.summary)]);
  }
  if (changed("files")) {
    parts.push(["files", parseFiles(text.files)]);
  }
  if (changed("tags")) {
    parts.push(["tags", parseTags(text.tags)]);
  }
  const changes: Record<string, unknown> = {};
  for (const [key, part] of parts) {
    if (!part.ok) {
      return { ok: false, error: part.error };
    }
    changes[key] = part.value;
  }
  return { ok: true, changes: changes as TaskChanges };
}
