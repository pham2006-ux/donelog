// Runs the tests inside a real VS Code, with a fresh folder that the real
// donelog CLI has set up. The CLI comes from DONELOG_TEST_CLI, or from the
// repository's .venv (created by `uv sync` in the parent folder).
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig } from "@vscode/test-cli";

const here = dirname(fileURLToPath(import.meta.url));
const venvCli =
  process.platform === "win32"
    ? resolve(here, "..", ".venv", "Scripts", "donelog.exe")
    : resolve(here, "..", ".venv", "bin", "donelog");
const cli = process.env.DONELOG_TEST_CLI || venvCli;
if (!existsSync(cli)) {
  throw new Error(`donelog CLI not found at ${cli}. Run "uv sync" in the repository root first.`);
}

const workspace = mkdtempSync(join(tmpdir(), "donelog-vscode-test-"));
const run = (...args) => execFileSync(cli, args, { cwd: workspace, encoding: "utf8" });
run("init", "--json");
run("add", "--json", "--", "Seed todo");
run("add", "--status", "done", "--json", "--", "Seed done");

export default defineConfig({
  files: "out/test/**/*.test.js",
  workspaceFolder: workspace,
  env: { DONELOG_TEST_CLI: cli },
  mocha: { ui: "tdd", timeout: 30000 },
});
