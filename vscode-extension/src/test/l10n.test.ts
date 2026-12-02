// Every text has a Japanese translation, and no translation is left over.
import * as assert from "node:assert/strict";
import * as fs from "node:fs";
import * as path from "node:path";

const root = path.resolve(__dirname, "..", "..");

function readJson(file: string): Record<string, unknown> {
  return JSON.parse(fs.readFileSync(path.join(root, file), "utf8")) as Record<string, unknown>;
}

function messagesInSource(): Set<string> {
  const pattern = /(?:l10n\.t|\bt)\(\s*"((?:[^"\\]|\\.)*)"/g;
  const keys = new Set<string>();
  for (const file of fs.readdirSync(path.join(root, "src"))) {
    if (!file.endsWith(".ts")) {
      continue;
    }
    const text = fs.readFileSync(path.join(root, "src", file), "utf8");
    for (const match of text.matchAll(pattern)) {
      keys.add(JSON.parse(`"${match[1] ?? ""}"`) as string);
    }
  }
  return keys;
}

suite("translations", () => {
  test("every run-time message has a Japanese translation and none is unused", () => {
    const used = messagesInSource();
    const translated = new Set(Object.keys(readJson("l10n/bundle.l10n.ja.json")));
    assert.ok(used.size > 50, "messages were not found in the source");
    assert.deepEqual([...used].filter((key) => !translated.has(key)), [], "missing translations");
    assert.deepEqual([...translated].filter((key) => !used.has(key)), [], "unused translations");
  });

  test("placeholders such as {0} are kept in the translation", () => {
    for (const [english, japanese] of Object.entries(readJson("l10n/bundle.l10n.ja.json"))) {
      const placeholders = (text: string): string[] => (text.match(/\{\d\}/g) ?? []).sort();
      assert.deepEqual(placeholders(String(japanese)), placeholders(english), english);
    }
  });

  test("package.json texts exist in English and Japanese", () => {
    const manifest = fs.readFileSync(path.join(root, "package.json"), "utf8");
    const used = new Set([...manifest.matchAll(/"%([^%"]+)%"/g)].map((match) => match[1] ?? ""));
    const english = Object.keys(readJson("package.nls.json"));
    const japanese = Object.keys(readJson("package.nls.ja.json"));
    assert.deepEqual([...used].filter((key) => !english.includes(key)), []);
    assert.deepEqual(english.filter((key) => !used.has(key)), []);
    assert.deepEqual([...japanese].sort(), [...english].sort());
  });
});
