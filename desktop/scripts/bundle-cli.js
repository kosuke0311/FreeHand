const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "../..");
const windows = process.platform === "win32";
const signed = process.argv.includes("--signed");
const signing = require("./windows-sign");
function run(command, args, env = process.env) {
  const result = spawnSync(command, args, { cwd: root, stdio: "inherit", env });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} failed (exit ${result.status})`);
}

if (signed) {
  if (!windows) throw new Error("Build the signed Windows desktop on Windows.");
  signing.signOptions();
}
run("uv", ["run", ...(windows ? ["--extra", "copilot"] : []), "--with", "pyinstaller",
  "python", "-m", "PyInstaller", "--noconfirm", "--clean",
  "--onedir", "--name", "freehand", "--distpath", "desktop/runtime", "--workpath", "desktop/.pyinstaller",
  "--specpath", "desktop/.pyinstaller", "--collect-all", "freehand", "--collect-all", "anthropic",
  "--collect-all", "prompt_toolkit", "--collect-all", "rich", "--hidden-import", "freehand.terminal_child",
  "--hidden-import", "freehand.__main__", ...(windows ? ["--collect-all", "winpty", "--collect-all", "copilot"] : []),
  "desktop/bundle_entry.py"]);
if (signed) signing.signPath(path.join(root, "desktop/runtime/freehand"));
const home = fs.mkdtempSync(path.join(os.tmpdir(), "freehand-build-"));
try {
  const executable = path.join(root, "desktop/runtime/freehand", windows ? "freehand.exe" : "freehand");
  run(executable, ["--version"], { ...process.env, FREEHAND_HOME: home });
  if (windows) {
    // With stdin closed the adapter imports the SDK, then exits without starting a login or downloading the runtime.
    const adapter = spawnSync(executable, ["__copilot__"], {
      input: "", encoding: "utf8", timeout: 30000, env: { ...process.env, FREEHAND_HOME: home },
    });
    if (adapter.error) throw adapter.error;
    if (adapter.status !== 0 || adapter.stdout.trim()) throw new Error("Bundled Copilot adapter failed to load");
  }
} finally {
  fs.rmSync(home, { recursive: true, force: true });
}
