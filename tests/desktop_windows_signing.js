const assert = require("node:assert/strict");
const childProcess = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { signOptions, signPath } = require("../desktop/scripts/windows-sign");

const thumbprint = "a".repeat(40);

test("select exactly one signing identity and timestamp with SHA-256", () => {
  const local = signOptions({ FREEHAND_SIGN_THUMBPRINT: thumbprint });
  assert.deepEqual(local.args.slice(-5), ["SHA256", "/s", "My", "/sha1", thumbprint]);
  const azure = { FREEHAND_SIGN_DLIB: __filename, FREEHAND_SIGN_METADATA: __filename };
  assert.deepEqual(signOptions(azure).args, ["sign", "/fd", "SHA256", "/tr", "http://timestamp.acs.microsoft.com",
    "/td", "SHA256", "/dlib", __filename, "/dmdf", __filename]);
  for (const invalid of [{}, { FREEHAND_SIGN_THUMBPRINT: "invalid" }, { FREEHAND_SIGN_METADATA: __filename },
    { ...azure, FREEHAND_SIGN_THUMBPRINT: thumbprint }, { ...azure, FREEHAND_SIGN_DLIB: "relative.dll" }]) {
    assert.throws(() => signOptions(invalid));
  }
});

test("preserve valid vendor signatures, sign and verify unsigned files, and propagate errors", t => {
  const original = process.env;
  t.after(() => { process.env = original; });
  process.env = { ...original, FREEHAND_SIGN_THUMBPRINT: thumbprint, FREEHAND_SIGNTOOL: "test-signtool" };
  delete process.env.FREEHAND_SIGN_DLIB;
  delete process.env.FREEHAND_SIGN_METADATA;
  const file = path.join(__dirname, "native module.pyd");
  let status = "NotSigned";
  let fail;
  const calls = [];
  t.mock.method(childProcess, "execFileSync", (tool, args) => {
    if (tool === "powershell.exe") return JSON.stringify([{ file: "vendor.dll", status: "Valid" }, { file, status }]);
    assert.equal(tool, "test-signtool");
    calls.push(args);
    if (args[0] === fail) throw new Error("SignTool failed");
  });
  signPath(__dirname);
  assert.deepEqual(calls, [[...signOptions().args, file], ["verify", "/pa", "/tw", file]]);
  for (fail of ["sign", "verify"]) {
    calls.length = 0;
    assert.throws(() => signPath(__dirname), /SignTool failed/);
    assert.equal(calls.at(-1)[0], fail);
  }
  calls.length = 0;
  status = "HashMismatch";
  assert.throws(() => signPath(__dirname), /HashMismatch/);
  assert.equal(calls.length, 0);
});

test("NSIS signs the temporary generator and stops if the signing hook fails", { skip: !process.env.MAKENSIS }, t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "freehand nsis "));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const include = "sign-uninstaller-generator.nsh";
  fs.copyFileSync(path.join(__dirname, "../desktop/scripts", include), path.join(dir, include));
  fs.writeFileSync(path.join(dir, "windows-sign.js"), [
    'const fs = require("node:fs");',
    'if (!fs.statSync(process.argv[2]).isFile()) process.exit(1);',
    'fs.writeFileSync(process.argv[2] + ".called", "ok");',
    'process.exit(Number(process.env.TEST_SIGN_EXIT));',
  ].join("\n"));
  const script = path.join(dir, "test.nsi");
  const output = path.join(dir, "generator test.exe");
  fs.writeFileSync(script, ['Name "Signing test"', 'RequestExecutionLevel user', `OutFile "${output}"`,
    '!define BUILD_UNINSTALLER', `!include "${path.join(dir, include)}"`, 'Section', 'SectionEnd'].join("\n"));
  function compile(exit) {
    return childProcess.spawnSync(process.env.MAKENSIS, ["/V2", script], { encoding: "utf8",
      env: { ...process.env, FREEHAND_SIGN_NODE: process.execPath, TEST_SIGN_EXIT: String(exit) } });
  }
  const success = compile(0);
  assert.equal(success.status, 0, success.error?.message || success.stdout + success.stderr);
  assert.ok(fs.existsSync(output + ".called"));
  assert.notEqual(compile(1).status, 0);
});
