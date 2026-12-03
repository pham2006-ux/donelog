// Find the donelog (and uv) commands without ever looking in the open folder.
//
// The extension runs these commands itself. A repository could ship its own
// "donelog.exe", so only absolute PATH entries and the user's own tool folder
// (~/.local/bin, where `uv tool install` puts commands) are searched.

import * as path from "node:path";

export interface SearchEnvironment {
  readonly pathVariable: string;
  readonly platform: NodeJS.Platform;
  readonly homeDir: string;
  /** The open folders. PATH entries inside them are skipped. */
  readonly excludedFolders: readonly string[];
  readonly isExecutableFile: (file: string) => boolean;
}

export type InvalidSettingReason = "notAbsolute" | "notFound" | "notExe";

export type Resolution =
  | { readonly kind: "found"; readonly path: string }
  | { readonly kind: "missing" }
  | { readonly kind: "invalidSetting"; readonly reason: InvalidSettingReason };

function pathModule(platform: NodeJS.Platform): path.PlatformPath {
  return platform === "win32" ? path.win32 : path.posix;
}

function fileName(name: string, platform: NodeJS.Platform): string {
  // Only real programs: a .cmd/.bat file would have to run through cmd.exe.
  return platform === "win32" ? `${name}.exe` : name;
}

/** True when `folder` is `parent` or inside it (case-insensitive on Windows). */
export function isInside(folder: string, parent: string, platform: NodeJS.Platform): boolean {
  const paths = pathModule(platform);
  const normalize = (value: string): string => {
    const resolved = paths.resolve(value);
    return platform === "win32" ? resolved.toLowerCase() : resolved;
  };
  const relative = paths.relative(normalize(parent), normalize(folder));
  const goesUp = relative === ".." || relative.startsWith(`..${paths.sep}`); // not "..name"
  return relative === "" || (!goesUp && !paths.isAbsolute(relative));
}

function searchFolders(env: SearchEnvironment): readonly string[] {
  const paths = pathModule(env.platform);
  const separator = env.platform === "win32" ? ";" : ":";
  const fromPath = env.pathVariable
    .split(separator)
    .map((entry) => entry.trim().replace(/^"(.*)"$/, "$1"))
    .filter((entry) => entry !== "" && paths.isAbsolute(entry))
    .filter((entry) => !env.excludedFolders.some((folder) => isInside(entry, folder, env.platform)));
  const userTools = env.homeDir ? [paths.join(env.homeDir, ".local", "bin")] : [];
  return [...fromPath, ...userTools];
}

/** Find a program by name on PATH or in ~/.local/bin. */
export function findCommand(name: string, env: SearchEnvironment): string | undefined {
  const paths = pathModule(env.platform);
  const file = fileName(name, env.platform);
  for (const folder of searchFolders(env)) {
    const candidate = paths.join(folder, file);
    if (env.isExecutableFile(candidate)) {
      return candidate;
    }
  }
  return undefined;
}

/** Use the `donelog.path` setting when it is set, otherwise search for `donelog`. */
export function resolveDonelog(configuredPath: string, env: SearchEnvironment): Resolution {
  const setting = configuredPath.trim();
  if (setting === "") {
    const found = findCommand("donelog", env);
    return found ? { kind: "found", path: found } : { kind: "missing" };
  }
  const paths = pathModule(env.platform);
  if (!paths.isAbsolute(setting)) {
    return { kind: "invalidSetting", reason: "notAbsolute" };
  }
  if (env.platform === "win32" && !/\.exe$/i.test(setting)) {
    return { kind: "invalidSetting", reason: "notExe" }; // .cmd/.bat/.ps1 would need a shell
  }
  if (!env.isExecutableFile(setting)) {
    return { kind: "invalidSetting", reason: "notFound" };
  }
  return { kind: "found", path: setting };
}
