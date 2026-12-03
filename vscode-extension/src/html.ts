// HTML for the detail panel. Task text is written by AI agents, so every
// value is escaped and the page allows no scripts at all.

import type { Answer, CheckState, Status, Task, Verdict } from "./types";

export interface TaskLabels {
  readonly status: Readonly<Record<Status, string>>;
  readonly source: string;
  readonly created: string;
  readonly updated: string;
  readonly completed: string;
  readonly summary: string;
  readonly noSummary: string;
  readonly files: string;
  readonly tags: string;
  readonly aiCheck: string;
  readonly verified: string;
  readonly notChecked: string;
  readonly checkNote: string;
  readonly markDone: string;
  readonly changeStatus: string;
  readonly copyId: string;
  readonly edit: string;
  readonly delete: string;
  readonly openFile: string;
}

export interface AnswerLabels {
  readonly question: string;
  readonly verdict: Readonly<Record<Verdict, string>>;
  readonly evidence: string;
  readonly noEvidence: string;
  readonly droppedNote: (count: number) => string;
}

const ESCAPES: Readonly<Record<string, string>> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (char) => ESCAPES[char] ?? char);
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** "2026-12-02 15:35" in the computer's time zone. Unknown formats are shown as they are. */
export function formatLocalTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

// The commands that links in the panel may run. Each page is allowed only what its
// own buttons need, so the AI answer page (AI-written text) cannot reach Delete.
export const TASK_PAGE_COMMANDS = [
  "donelog.markDone",
  "donelog.changeStatus",
  "donelog.editTask",
  "donelog.copyId",
  "donelog.deleteTasks",
  "donelog.openFile",
] as const;
export const ANSWER_PAGE_COMMANDS = ["donelog.showTask"] as const;
export const DOCTOR_PAGE_COMMANDS = ["donelog.doctor", "donelog.initialize", "donelog.connectClaude"] as const;
export const PANEL_COMMANDS = [...TASK_PAGE_COMMANDS, ...ANSWER_PAGE_COMMANDS, ...DOCTOR_PAGE_COMMANDS] as const;

export type PanelCommand = (typeof PANEL_COMMANDS)[number];

export function commandLink(command: PanelCommand, args: readonly (string | number)[]): string {
  return `command:${command}?${encodeURIComponent(JSON.stringify(args))}`;
}

/** A link that opens a task in the panel. */
export function showTaskLink(task: Task): string {
  return commandLink("donelog.showTask", [task.id]);
}

const STYLE = `
  body { font-family: var(--vscode-font-family); color: var(--vscode-foreground);
         line-height: 1.6; padding: 0 20px 24px; max-width: 900px; }
  h1 { font-size: 1.4em; margin-bottom: 4px; }
  .id { color: var(--vscode-descriptionForeground); font-weight: normal; margin-right: 6px; }
  .badge { display: inline-block; padding: 1px 10px; border-radius: 10px; font-size: 0.9em;
           color: var(--vscode-badge-foreground); background: var(--vscode-badge-background); }
  .badge.done { background: var(--vscode-charts-green); color: var(--vscode-editor-background); }
  .badge.in_progress { background: var(--vscode-charts-blue); color: var(--vscode-editor-background); }
  .badge.todo { background: var(--vscode-charts-yellow); color: var(--vscode-editor-background); }
  .badge.not_found { background: var(--vscode-disabledForeground); color: var(--vscode-editor-background); }
  table { border-collapse: collapse; margin: 12px 0; }
  th { text-align: left; font-weight: normal; color: var(--vscode-descriptionForeground);
       padding: 2px 16px 2px 0; vertical-align: top; }
  td { padding: 2px 0; }
  h2 { font-size: 1.05em; margin: 20px 0 6px; }
  .summary { white-space: pre-wrap; margin: 0; }
  .muted { color: var(--vscode-descriptionForeground); }
  ul { padding-left: 20px; margin: 4px 0; }
  code { font-family: var(--vscode-editor-font-family); }
  a { color: var(--vscode-textLink-foreground); }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 4px; }
  .actions a { padding: 3px 12px; border-radius: 2px; text-decoration: none;
               color: var(--vscode-button-secondaryForeground);
               background: var(--vscode-button-secondaryBackground); }
  .actions a:hover { background: var(--vscode-button-secondaryHoverBackground); }
  .actions a.primary { color: var(--vscode-button-foreground); background: var(--vscode-button-background); }
  .actions a.primary:hover { background: var(--vscode-button-hoverBackground); }
  .checks { list-style: none; padding: 0; margin: 12px 0; }
  .checks > li { display: flex; gap: 10px; padding: 8px 0;
                 border-bottom: 1px solid var(--vscode-panel-border, transparent); }
  .mark { font-weight: bold; width: 1.2em; text-align: center; flex: none; }
  .ok { color: var(--vscode-charts-green); }
  .warning { color: var(--vscode-charts-yellow); }
  .error { color: var(--vscode-errorForeground); }
  .check-title { font-weight: bold; margin-right: 6px; }
  .detail { margin: 2px 0 0; font-size: 0.92em; }
  .fix { margin: 4px 0 0; }
  .checks .actions { margin: 6px 0 0; }
`;

function page(title: string, body: string): string {
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>${escapeHtml(title)}</title>
<style>${STYLE}</style>
</head>
<body>
${body}
</body>
</html>`;
}

function fileList(files: readonly string[], openLabel: string): string {
  const rows = files.map(
    (file) =>
      `<li><a href="${escapeHtml(commandLink("donelog.openFile", [file]))}" title="${escapeHtml(openLabel)}">` +
      `<code>${escapeHtml(file)}</code></a></li>`,
  );
  return `<ul>${rows.join("")}</ul>`;
}

function actionLink(label: string, href: string, primary = false): string {
  return `<a${primary ? ' class="primary"' : ""} href="${escapeHtml(href)}">${escapeHtml(label)}</a>`;
}

function taskActions(task: Task, labels: TaskLabels): string {
  const links = [
    ...(task.status === "done" ? [] : [actionLink(labels.markDone, commandLink("donelog.markDone", [task.id]), true)]),
    actionLink(labels.changeStatus, commandLink("donelog.changeStatus", [task.id])),
    actionLink(labels.edit, commandLink("donelog.editTask", [task.id])),
    actionLink(labels.copyId, commandLink("donelog.copyId", [task.id])),
    // Deleting always asks first, in a dialog the page cannot answer.
    actionLink(labels.delete, commandLink("donelog.deleteTasks", [task.id])),
  ];
  return `<div class="actions">${links.join("")}</div>`;
}

export function renderTaskPage(task: Task, labels: TaskLabels): string {
  const source = task.agent ? `${task.source} (${task.agent})` : task.source;
  const rows: string[] = [
    `<tr><th>${escapeHtml(labels.source)}</th><td>${escapeHtml(source)}</td></tr>`,
    `<tr><th>${escapeHtml(labels.created)}</th><td>${escapeHtml(formatLocalTime(task.createdAt))}</td></tr>`,
    `<tr><th>${escapeHtml(labels.updated)}</th><td>${escapeHtml(formatLocalTime(task.updatedAt))}</td></tr>`,
  ];
  if (task.completedAt) {
    rows.push(
      `<tr><th>${escapeHtml(labels.completed)}</th><td>${escapeHtml(formatLocalTime(task.completedAt))}</td></tr>`,
    );
  }
  if (task.status === "done") {
    const check = task.verifiedAt ? `${labels.verified} (${formatLocalTime(task.verifiedAt)})` : labels.notChecked;
    rows.push(`<tr><th>${escapeHtml(labels.aiCheck)}</th><td>${escapeHtml(check)}</td></tr>`);
  }
  const summary = task.summary.trim()
    ? `<p class="summary">${escapeHtml(task.summary)}</p>`
    : `<p class="muted">${escapeHtml(labels.noSummary)}</p>`;
  const sections = [
    `<h1><span class="id">${escapeHtml(task.displayId)}</span>${escapeHtml(task.title)}</h1>`,
    `<span class="badge ${task.status}">${escapeHtml(labels.status[task.status])}</span>`,
    taskActions(task, labels),
    `<table>${rows.join("")}</table>`,
    `<h2>${escapeHtml(labels.summary)}</h2>`,
    summary,
  ];
  if (task.checkNote.trim() && task.checkedAt) {
    sections.push(
      `<h2>${escapeHtml(labels.checkNote)}</h2>`,
      `<p class="summary">${escapeHtml(task.checkNote)}</p>`,
      `<p class="muted">${escapeHtml(formatLocalTime(task.checkedAt))}</p>`,
    );
  }
  if (task.files.length > 0) {
    sections.push(`<h2>${escapeHtml(labels.files)}</h2>`, fileList(task.files, labels.openFile));
  }
  if (task.tags.length > 0) {
    sections.push(`<h2>${escapeHtml(labels.tags)}</h2>`, `<p>${escapeHtml(task.tags.join(", "))}</p>`);
  }
  return page(`${task.displayId} ${task.title}`, sections.join("\n"));
}

/** A button under a check: a donelog command, or a web page (opened in the browser). */
export type DoctorButton =
  | { readonly label: string; readonly command: PanelCommand }
  | { readonly label: string; readonly url: string };

/** One check of `donelog doctor`, already translated. */
export interface DoctorRow {
  readonly state: CheckState;
  readonly title: string;
  readonly headline: string;
  /** The CLI's own words, shown smaller (they can name files and errors). */
  readonly detail: string;
  readonly fix: string;
  readonly button?: DoctorButton;
}

export interface DoctorPage {
  readonly heading: string;
  readonly summary: string;
  readonly summaryState: CheckState;
  readonly version: string;
  readonly fixLabel: string;
  readonly checkAgain: string;
  readonly rows: readonly DoctorRow[];
}

const CHECK_MARKS: Readonly<Record<CheckState, string>> = { ok: "✓", warning: "!", error: "✗" };

/** Escape the text, and show the parts in `backticks` as code (commands, file names). */
export function withCode(text: string): string {
  const parts = text.split("`");
  if (parts.length % 2 === 0) {
    return escapeHtml(text); // an unpaired backtick: show the text as it is
  }
  return parts.map((part, index) => (index % 2 === 1 ? `<code>${escapeHtml(part)}</code>` : escapeHtml(part))).join("");
}

function buttonLink(button: DoctorButton): string {
  const href = "command" in button ? commandLink(button.command, []) : button.url;
  return `<div class="actions">${actionLink(button.label, href, true)}</div>`;
}

function doctorRow(row: DoctorRow, fixLabel: string): string {
  const parts = [
    `<div><span class="check-title">${escapeHtml(row.title)}</span>${escapeHtml(row.headline)}</div>`,
  ];
  if (row.detail.trim() && row.detail !== row.headline) {
    parts.push(`<p class="detail muted">${withCode(row.detail)}</p>`);
  }
  if (row.fix.trim()) {
    parts.push(`<p class="fix">${escapeHtml(fixLabel)}: ${withCode(row.fix)}</p>`);
  }
  if (row.button) {
    parts.push(buttonLink(row.button));
  }
  return (
    `<li><span class="mark ${row.state}">${CHECK_MARKS[row.state]}</span>` +
    `<div>${parts.join("")}</div></li>`
  );
}

export function renderDoctorPage(view: DoctorPage): string {
  const sections = [
    `<h1>${escapeHtml(view.heading)}</h1>`,
    `<p><span class="mark ${view.summaryState}">${CHECK_MARKS[view.summaryState]}</span> ` +
      `${escapeHtml(view.summary)}</p>`,
    `<ul class="checks">${view.rows.map((row) => doctorRow(row, view.fixLabel)).join("")}</ul>`,
    `<div class="actions">${actionLink(view.checkAgain, commandLink("donelog.doctor", []))}</div>`,
    `<p class="muted">${escapeHtml(view.version)}</p>`,
  ];
  return page(view.heading, sections.join("\n"));
}

export function renderAnswerPage(question: string, answer: Answer, labels: AnswerLabels): string {
  const evidence =
    answer.tasks.length > 0
      ? `<ul>${answer.tasks
          .map(
            (task) =>
              `<li><a href="${escapeHtml(showTaskLink(task))}">${escapeHtml(task.displayId)}</a> ` +
              `${escapeHtml(task.title)} <span class="muted">(${escapeHtml(labels.verdict[task.status])})</span></li>`,
          )
          .join("")}</ul>`
      : `<p class="muted">${escapeHtml(labels.noEvidence)}</p>`;
  const sections = [
    `<p class="muted">${escapeHtml(labels.question)}</p>`,
    `<h1>${escapeHtml(question)}</h1>`,
    `<span class="badge ${answer.verdict}">${escapeHtml(labels.verdict[answer.verdict])}</span>`,
    answer.explanation.trim() ? `<p class="summary">${escapeHtml(answer.explanation)}</p>` : "",
    `<h2>${escapeHtml(labels.evidence)}</h2>`,
    evidence,
  ];
  if (answer.droppedIds.length > 0) {
    sections.push(`<p class="muted">${escapeHtml(labels.droppedNote(answer.droppedIds.length))}</p>`);
  }
  return page(question, sections.join("\n"));
}
