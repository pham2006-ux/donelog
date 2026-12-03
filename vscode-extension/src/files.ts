// Opening a file that a task names. The names are written by AI agents, so a
// name only counts when it points inside the project folder.

import * as path from "node:path";

import { isInside } from "./executable";

// Names that Windows treats as devices in any folder, such as CON or COM1.txt.
const WINDOWS_DEVICE = /^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)\s*(\..*)?$/i;

function hasWindowsDevicePart(relative: string): boolean {
  return relative.split(/[\\/]/).some((part) => {
    const name = part.replace(/[. ]+$/, ""); // Windows ignores trailing dots and spaces
    return WINDOWS_DEVICE.test(name) || part.includes(":"); // ":" also opens alternate streams
  });
}

/** The full path of `file` (relative to the project, or absolute), or undefined if it is outside. */
export function resolveTaskFile(
  projectRoot: string,
  file: string,
  platform: NodeJS.Platform = process.platform,
): string | undefined {
  const paths = platform === "win32" ? path.win32 : path.posix;
  const name = file.trim();
  if (name === "") {
    return undefined;
  }
  const root = paths.resolve(projectRoot);
  const full = paths.resolve(root, name);
  const isRoot = platform === "win32" ? full.toLowerCase() === root.toLowerCase() : full === root;
  if (isRoot || !isInside(full, root, platform)) {
    return undefined;
  }
  if (platform === "win32" && hasWindowsDevicePart(paths.relative(root, full))) {
    return undefined;
  }
  return full;
}

/**
 * The folder that holds .donelog/: the open folder or one of its parents, as the
 * CLI finds it. Falls back to the open folder.
 */
export function findProjectRoot(folder: string, exists: (file: string) => boolean): string {
  let current = path.resolve(folder);
  for (;;) {
    if (exists(path.join(current, ".donelog"))) {
      return current;
    }
    const parent = path.dirname(current);
    if (parent === current) {
      return folder;
    }
    current = parent;
  }
}
