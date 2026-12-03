// Every text the user sees at run time. The English text is the key; the
// Japanese translation is in l10n/bundle.l10n.ja.json.

import * as vscode from "vscode";

import { DonelogError } from "./cli";
import type { InvalidSettingReason } from "./executable";
import type { AnswerLabels, DoctorButton, DoctorPage, TaskLabels } from "./html";
import type { TaskFormLabels } from "./taskFormHtml";
import type { CheckState, DoctorAction, DoctorCheck, DoctorResult, Status, Task, Verdict } from "./types";

export function t(message: string, ...args: Array<string | number | boolean>): string {
  return vscode.l10n.t(message, ...args);
}

export function statusLabels(): Record<Status, string> {
  return {
    todo: t("Not started"),
    in_progress: t("In progress"),
    done: t("Done"),
  };
}

/**
 * The texts of the task form: for adding without an ID, for editing with the
 * task's ID ("T-0007"). The title limit is added by the form.
 */
export function taskFormLabels(displayId?: string): Omit<TaskFormLabels, "titleMax"> {
  const editing = displayId !== undefined;
  return {
    heading: editing ? t("Edit {0}", displayId) : t("Add Task"),
    title: t("Title"),
    status: t("Status"),
    statuses: statusLabels(),
    details: t("Details"),
    detailsHint: t("What was done, or what to do. You can write several lines."),
    detailsPlaceholder: t("- Added the login form\n- Checked it in the browser"),
    more: t("Files and tags (optional)"),
    files: t("Files"),
    filesHint: t("One per line, from the project folder. Example: src/login.ts"),
    tags: t("Tags"),
    tagsHint: t("Separate them with commas. Example: login, ui"),
    submit: editing ? t("Save") : t("Add"),
    cancel: t("Cancel"),
    shortcut: editing ? t("Ctrl+Enter saves too.") : t("Ctrl+Enter adds the task too."),
  };
}

export function verdictLabels(): Record<Verdict, string> {
  return { ...statusLabels(), not_found: t("Not recorded") };
}

export function taskLabels(): TaskLabels {
  return {
    status: statusLabels(),
    source: t("Recorded by"),
    created: t("Created"),
    updated: t("Updated"),
    completed: t("Completed"),
    summary: t("Summary"),
    noSummary: t("No summary."),
    files: t("Files"),
    tags: t("Tags"),
    aiCheck: t("AI check"),
    verified: t("Verified"),
    notChecked: t("Not checked yet"),
    checkNote: t("Check note"),
    markDone: t("Mark as Done"),
    changeStatus: t("Change Status..."),
    copyId: t("Copy ID"),
    edit: t("Edit"),
    delete: t("Delete"),
    openFile: t("Open this file"),
  };
}

export function answerLabels(): AnswerLabels {
  return {
    question: t("Question"),
    verdict: verdictLabels(),
    evidence: t("Evidence"),
    noEvidence: t("No related tasks were found."),
    droppedNote: (count) => t("Removed {0} task ID(s) that the task log does not have.", count),
  };
}

export const CLAUDE_CODE_URL = "https://docs.claude.com/en/docs/claude-code/overview";

function checkTitle(id: string): string {
  switch (id) {
    case "project":
      return t("Project");
    case "database":
      return t("Task log");
    case "config":
      return t("AI search");
    case "api":
      return "Anthropic API";
    case "claude_md":
      return "CLAUDE.md";
    case "claude":
      return "Claude Code";
    case "connection":
      return t("Connection");
    default:
      return id;
  }
}

/** A short sentence in the user's language. The CLI's English text is shown under it. */
function checkHeadline(check: DoctorCheck): string {
  switch (`${check.id}.${check.state}`) {
    case "project.ok":
      return t("donelog is set up in this folder.");
    case "project.error":
      return t("donelog is not set up in this folder yet.");
    case "database.ok":
      return t("The task log can be read.");
    case "database.error":
      return t("The task log cannot be read.");
    case "config.ok":
      return t("The AI search settings are fine.");
    case "config.error":
      return t(".donelog/config.json has a problem.");
    case "api.ok":
      return t("The Anthropic API is ready.");
    case "api.warning":
      return t("The Anthropic API is not ready, so Ask AI cannot use it.");
    case "claude_md.ok":
      return t("CLAUDE.md tells Claude Code to record its work.");
    case "claude_md.warning":
      return t("CLAUDE.md has no donelog instructions, so Claude Code may not record its work.");
    case "claude.ok":
      return t("Claude Code was found.");
    case "claude.warning":
      return t("Claude Code was not found. Without it, tasks are not recorded automatically.");
    case "connection.ok":
      return t("Claude Code can reach donelog in this folder.");
    case "connection.warning":
      return t("Some Claude Code sessions may not reach donelog.");
    case "connection.error":
      return t("Claude Code cannot reach donelog, so your work is not recorded.");
    default:
      return check.message;
  }
}

/**
 * How to fix a problem, in the user's language. When the page has a button for
 * it, the text points to the button. Other cases keep the CLI's English words.
 */
export function checkFix(check: DoctorCheck): string {
  if (!check.fix.trim()) {
    return "";
  }
  switch (`${check.id}.${check.action || "none"}`) {
    case "project.init":
      return t("Press “Start donelog in This Folder” below.");
    case "claude_md.init":
      return t("Press “Start donelog in This Folder” below and choose “Start and Update CLAUDE.md”. Your text in CLAUDE.md is kept.");
    case "claude.install_claude":
      return t("Install Claude Code, then press “Check Again”.");
    case "connection.connect":
      return t("Press “Connect Claude Code” below, then restart Claude Code.");
    case "connection.none":
      return check.state === "error"
        ? t("In a terminal in this folder, run `claude mcp remove donelog -s local`, then press “Check Again”.")
        : t("In a terminal in this folder, run `claude mcp list` to see the connection.");
    default:
      return check.fix;
  }
}

function checkButton(action: DoctorAction): DoctorButton | undefined {
  switch (action) {
    case "init":
      return { label: t("Start donelog in This Folder"), command: "donelog.initialize" };
    case "connect":
      return { label: t("Connect Claude Code"), command: "donelog.connectClaude" };
    case "install_claude":
      return { label: t("How to Install Claude Code"), url: CLAUDE_CODE_URL };
    case "":
      return undefined;
  }
}

function doctorSummary(result: DoctorResult): { readonly text: string; readonly state: CheckState } {
  if (result.errors > 0) {
    return { text: t("{0} problem(s) found. Start with the items marked ✗.", result.errors), state: "error" };
  }
  if (result.warnings > 0) {
    return { text: t("donelog works, with {0} warning(s).", result.warnings), state: "warning" };
  }
  return { text: t("Everything looks good."), state: "ok" };
}

export function doctorPage(result: DoctorResult): DoctorPage {
  const summary = doctorSummary(result);
  return {
    heading: t("donelog Setup Check"),
    summary: summary.text,
    summaryState: summary.state,
    version: t("donelog {0}", result.version),
    fixLabel: t("How to fix"),
    checkAgain: t("Check Again"),
    rows: result.checks.map((check) => {
      const button = checkButton(check.action);
      return {
        state: check.state,
        title: checkTitle(check.id),
        headline: checkHeadline(check),
        detail: check.message,
        fix: checkFix(check),
        ...(button ? { button } : {}),
      };
    }),
  };
}

export type StepKind = "add" | "edit" | "status" | "delete";

/** What a step did, shown as "Undone: {0}" and "Redone: {0}". */
export function stepLabel(kind: StepKind, tasks: readonly Task[]): string {
  const [first] = tasks;
  const one = tasks.length === 1 && first !== undefined;
  switch (kind) {
    case "add":
      return t("adding {0}", first?.displayId ?? "");
    case "edit":
      return t("editing {0}", first?.displayId ?? "");
    case "status":
      return one ? t("the status change of {0}", first.displayId) : t("the status change of {0} tasks", tasks.length);
    case "delete":
      return one ? t("deleting {0}", first.displayId) : t("deleting {0} tasks", tasks.length);
  }
}

/** The Undo shortcut on this computer, for the delete question. */
export function undoKey(): string {
  return process.platform === "darwin" ? "Ctrl+Option+Z" : "Ctrl+Alt+Z";
}

export function invalidSettingMessage(reason: InvalidSettingReason): string {
  switch (reason) {
    case "notAbsolute":
      return t("The donelog.path setting must be a full path.");
    case "notExe":
      return t("The donelog.path setting must point to donelog.exe (not a .cmd, .bat or .ps1 file).");
    case "notFound":
      return t("The file in the donelog.path setting was not found.");
  }
}

/** A message for people. The CLI's own text is kept as the detail. */
export function describeError(error: unknown): string {
  if (!(error instanceof DonelogError)) {
    const text = error instanceof Error ? error.message : String(error);
    return t("donelog failed: {0}", text);
  }
  switch (error.code) {
    case "not_found":
      return t("That task was not found.");
    case "invalid":
      return t("donelog did not accept the input: {0}", error.message);
    case "config":
      return t(".donelog/config.json has a problem: {0}", error.message);
    case "ask_failed":
      return t("The AI could not answer: {0}", error.message);
    case "database":
      return t("donelog could not read or write its task database: {0}", error.message);
    case "io":
      return t("donelog could not write the file: {0}", error.message);
    case "conflict":
      return t(
        "A task was changed after that step (for example by an AI), so nothing was put back. The step was removed, so the next Undo goes to the step before it.",
      );
    case "timeout":
      return t("donelog did not finish in time.");
    case "cancelled":
      return t("Cancelled.");
    case "cli_missing":
      return t("The donelog command was not found.");
    case "not_initialized":
      return t("donelog is not set up in this folder yet.");
    case "bad_output":
      return t("donelog sent an unexpected reply. Update donelog to the latest version. Details: {0}", error.message);
    case "failed":
      return t("donelog failed: {0}", error.message);
  }
}
