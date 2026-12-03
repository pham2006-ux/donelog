// The task form, for adding a task or editing one: title, status, details, and
// (folded away) files and tags. Unlike the detail panel, this page runs one small
// script: ours, allowed by a nonce.

import { escapeHtml } from "./html";
import { STATUSES, type Status } from "./types";

export interface TaskFormLabels {
  readonly heading: string;
  readonly title: string;
  readonly status: string;
  readonly statuses: Readonly<Record<Status, string>>;
  readonly details: string;
  readonly detailsHint: string;
  readonly detailsPlaceholder: string;
  readonly more: string;
  readonly files: string;
  readonly filesHint: string;
  readonly tags: string;
  readonly tagsHint: string;
  /** The main button: "Add" or "Save". */
  readonly submit: string;
  readonly cancel: string;
  readonly shortcut: string;
  readonly titleMax: number;
}

/** What the form shows when it opens: the task being edited. */
export interface TaskFormValues {
  readonly title: string;
  readonly status: Status;
  readonly summary: string;
  readonly files: readonly string[];
  readonly tags: readonly string[];
}

const EMPTY: TaskFormValues = { title: "", status: "todo", summary: "", files: [], tags: [] };

const STYLE = `
  body { font-family: var(--vscode-font-family); font-size: var(--vscode-font-size); color: var(--vscode-foreground);
         padding: 0 24px 24px; max-width: 760px; line-height: 1.5; }
  h1 { font-size: 1.4em; margin: 18px 0 8px; }
  .field { margin: 16px 0; border: none; padding: 0; }
  label.name, legend { display: block; font-weight: 600; margin-bottom: 4px; padding: 0; }
  .choice { display: inline-flex; align-items: center; gap: 4px; margin-right: 18px; cursor: pointer; }
  input[type=text], textarea { width: 100%; box-sizing: border-box; padding: 5px 8px; border-radius: 2px;
         color: var(--vscode-input-foreground); background: var(--vscode-input-background);
         border: 1px solid var(--vscode-input-border, var(--vscode-panel-border, transparent));
         font-family: inherit; font-size: inherit; }
  textarea { resize: vertical; line-height: 1.5; }
  input:focus, textarea:focus { outline: 1px solid var(--vscode-focusBorder); outline-offset: -1px; }
  .hint { color: var(--vscode-descriptionForeground); font-size: 0.92em; margin: 0 0 4px; }
  .counter { text-align: right; }
  .counter.over { color: var(--vscode-errorForeground); font-weight: 600; }
  details { margin: 16px 0; }
  summary { cursor: pointer; color: var(--vscode-textLink-foreground); }
  .error { color: var(--vscode-errorForeground); min-height: 1.5em; margin: 8px 0; }
  .buttons { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  button { padding: 5px 16px; border: none; border-radius: 2px; cursor: pointer; font-family: inherit; font-size: inherit;
           color: var(--vscode-button-foreground); background: var(--vscode-button-background); }
  button:hover { background: var(--vscode-button-hoverBackground); }
  button.secondary { color: var(--vscode-button-secondaryForeground); background: var(--vscode-button-secondaryBackground); }
  button.secondary:hover { background: var(--vscode-button-secondaryHoverBackground); }
  button:disabled { opacity: 0.6; cursor: default; }
`;

// No user text is put into the script: it only reads the form and posts it to the extension.
const SCRIPT = `
(function () {
  const vscode = acquireVsCodeApi();
  const form = document.getElementById("form");
  const title = document.getElementById("title");
  const summary = document.getElementById("summary");
  const counter = document.getElementById("counter");
  const error = document.getElementById("error");
  const submit = document.getElementById("submit");
  const cancel = document.getElementById("cancel");
  const max = Number(counter.dataset.max);
  let busy = false;

  function count() {
    const length = Array.from(title.value.trim()).length;
    counter.textContent = length + " / " + max;
    counter.classList.toggle("over", length > max);
  }
  function value(id) {
    return document.getElementById(id).value;
  }
  function send() {
    if (busy) {
      return;
    }
    busy = true;
    submit.disabled = true;
    cancel.disabled = true; // a started save cannot be stopped
    error.textContent = "";
    const checked = form.querySelector('input[name="status"]:checked');
    vscode.postMessage({
      type: "submit",
      title: value("title"),
      status: checked ? checked.value : "",
      summary: value("summary"),
      files: value("files"),
      tags: value("tags"),
    });
  }

  title.addEventListener("input", count);
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    send();
  });
  form.addEventListener("keydown", function (event) {
    // Enter also confirms Japanese input (IME); that Enter must not send the form.
    if (event.key !== "Enter" || event.isComposing || event.keyCode === 229) {
      return;
    }
    if (event.ctrlKey || event.metaKey) {
      event.preventDefault();
      send();
    } else if (event.target === title) {
      event.preventDefault();
      summary.focus();
    } else if (event.target.tagName === "INPUT") {
      event.preventDefault();
    }
  });
  cancel.addEventListener("click", function () {
    vscode.postMessage({ type: "cancel" });
  });
  window.addEventListener("message", function (event) {
    const message = event.data;
    if (message && message.type === "error") {
      busy = false;
      submit.disabled = false;
      cancel.disabled = false;
      error.textContent = String(message.message);
      title.focus();
    }
  });
  count();
  title.focus();
})();
`;

function statusChoices(labels: TaskFormLabels, chosen: Status): string {
  return STATUSES.map(
    (status) =>
      `<label class="choice"><input type="radio" name="status" value="${status}"${status === chosen ? " checked" : ""}>` +
      `${escapeHtml(labels.statuses[status])}</label>`,
  ).join("");
}

/**
 * `nonce` must be new for every page; only the script carrying it may run.
 * Without `values` the form is empty (adding); with them it shows the task (editing).
 */
export function renderTaskForm(labels: TaskFormLabels, nonce: string, values: TaskFormValues = EMPTY): string {
  const e = escapeHtml;
  // The browser drops one line break right after <textarea>, so one is added on purpose:
  // text that starts with an empty line keeps it.
  const area = (text: string): string => `\n${e(text)}`;
  const folded = values.files.length === 0 && values.tags.length === 0;
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${e(nonce)}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>${e(labels.heading)}</title>
<style>${STYLE}</style>
</head>
<body>
<form id="form" novalidate>
<h1>${e(labels.heading)}</h1>
<div class="field">
  <label class="name" for="title">${e(labels.title)}</label>
  <input id="title" type="text" autocomplete="off" value="${e(values.title)}">
  <div id="counter" class="hint counter" data-max="${labels.titleMax}">0 / ${labels.titleMax}</div>
</div>
<fieldset class="field">
  <legend>${e(labels.status)}</legend>
  ${statusChoices(labels, values.status)}
</fieldset>
<div class="field">
  <label class="name" for="summary">${e(labels.details)}</label>
  <p class="hint">${e(labels.detailsHint)}</p>
  <textarea id="summary" rows="8" placeholder="${e(labels.detailsPlaceholder)}">${area(values.summary)}</textarea>
</div>
<details${folded ? "" : " open"}>
  <summary>${e(labels.more)}</summary>
  <div class="field">
    <label class="name" for="files">${e(labels.files)}</label>
    <p class="hint">${e(labels.filesHint)}</p>
    <textarea id="files" rows="3" spellcheck="false">${area(values.files.join("\n"))}</textarea>
  </div>
  <div class="field">
    <label class="name" for="tags">${e(labels.tags)}</label>
    <p class="hint">${e(labels.tagsHint)}</p>
    <input id="tags" type="text" autocomplete="off" spellcheck="false" value="${e(values.tags.join(", "))}">
  </div>
</details>
<p id="error" class="error" role="alert"></p>
<div class="buttons">
  <button id="submit" type="submit">${e(labels.submit)}</button>
  <button id="cancel" type="button" class="secondary">${e(labels.cancel)}</button>
  <span class="hint">${e(labels.shortcut)}</span>
</div>
</form>
<script nonce="${e(nonce)}">${SCRIPT}</script>
</body>
</html>`;
}
