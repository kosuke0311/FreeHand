const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "../..");
const windows = process.platform === "win32";
function run(command, args, env = process.env) {
  const result = spawnSync(command, args, { cwd: root, stdio: "inherit", env });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} failed (exit ${result.status})`);
}

run("uv", ["run", "--with", "pyinstaller", "python", "-m", "PyInstaller", "--noconfirm", "--clean",
  "--onedir", "--name", "freehand", "--distpath", "desktop/runtime", "--workpath", "desktop/.pyinstaller",
  "--specpath", "desktop/.pyinstaller", "--collect-all", "freehand", "--collect-all", "anthropic",
  "--collect-all", "prompt_toolkit", "--collect-all", "rich", "--hidden-import", "freehand.terminal_child",
  "--hidden-import", "freehand.__main__", ...(windows ? ["--collect-all", "winpty"] : []), "desktop/bundle_entry.py"]);
const home = fs.mkdtempSync(path.join(os.tmpdir(), "freehand-build-"));
try {
  const executable = path.join(root, "desktop/runtime/freehand", windows ? "freehand.exe" : "freehand");
  run(executable, ["--version"], { ...process.env, FREEHAND_HOME: home });
} finally {
  fs.rmSync(home, { recursive: true, force: true });
}
