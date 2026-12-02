// Every text the user sees at run time. The English text is the key; the
// Japanese translation is in l10n/bundle.l10n.ja.json.

import * as vscode from "vscode";

import { DonelogError } from "./cli";
import type { InvalidSettingReason } from "./executable";
import type { AnswerLabels, TaskLabels } from "./html";
import type { Status, Verdict } from "./types";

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
