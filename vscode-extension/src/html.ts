// HTML for the detail panel. Task text is written by AI agents, so every
// value is escaped and the page allows no scripts at all.

import type { Answer, Status, Task, Verdict } from "./types";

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

/** A link that opens a task in the panel (only this command is allowed in the webview). */
export function showTaskLink(task: Task): string {
  const args = encodeURIComponent(JSON.stringify([task.id]));
  return `command:donelog.showTask?${args}`;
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

function codeList(items: readonly string[]): string {
  const rows = items.map((item) => `<li><code>${escapeHtml(item)}</code></li>`);
  return `<ul>${rows.join("")}</ul>`;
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
    sections.push(`<h2>${escapeHtml(labels.files)}</h2>`, codeList(task.files));
  }
  if (task.tags.length > 0) {
    sections.push(`<h2>${escapeHtml(labels.tags)}</h2>`, `<p>${escapeHtml(task.tags.join(", "))}</p>`);
  }
  return page(`${task.displayId} ${task.title}`, sections.join("\n"));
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
