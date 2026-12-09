const childProcess = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

// Use the certificate's thumbprint only to select the key. All file and timestamp digests use SHA-256.
function signOptions(env = process.env) {
  const thumbprint = env.FREEHAND_SIGN_THUMBPRINT?.trim();
  const metadata = env.FREEHAND_SIGN_METADATA;
  const dlib = env.FREEHAND_SIGN_DLIB;
  let key, timestamp;
  if (thumbprint && !metadata && !dlib && /^[0-9a-f]{40}$/i.test(thumbprint)) {
    key = ["/s", "My", "/sha1", thumbprint];
    timestamp = "http://timestamp.digicert.com";
  } else if (!thumbprint && metadata && dlib) {
    for (const file of [metadata, dlib]) {
      if (!path.isAbsolute(file) || !fs.statSync(file).isFile()) throw new Error("Expected an absolute signing path.");
    }
    key = ["/dlib", dlib, "/dmdf", metadata];
    timestamp = "http://timestamp.acs.microsoft.com";
  } else {
    throw new Error("Set FREEHAND_SIGN_THUMBPRINT (40 hex digits), or set both " +
      "FREEHAND_SIGN_METADATA and FREEHAND_SIGN_DLIB.");
  }
  return { tool: env.FREEHAND_SIGNTOOL || "signtool.exe", args: ["sign", "/fd", "SHA256", "/tr", timestamp,
    "/td", "SHA256", ...key] };
}

function signPath(target) {
  const { tool, args } = signOptions();
  // Preserve valid vendor signatures. An invalid existing signature is a build failure.
  const inspect = `
    $ErrorActionPreference = 'Stop'
    $env:PSModulePath = Join-Path $PSHOME 'Modules'
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $item = Get-Item -LiteralPath $env:FREEHAND_SIGN_TARGET
    $files = if ($item.PSIsContainer) {
      Get-ChildItem -LiteralPath $item.FullName -Recurse -File |
        Where-Object Extension -in '.exe','.dll','.pyd','.node'
    } else { $item }
    $rows = @(foreach ($file in $files) {
      $sig = Get-AuthenticodeSignature -LiteralPath $file.FullName
      [pscustomobject]@{file=$file.FullName; status=$sig.Status.ToString()}
    })
    ConvertTo-Json -InputObject $rows -Compress
  `;
  const json = childProcess.execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", inspect],
    { windowsHide: true, encoding: "utf8", env: { ...process.env, FREEHAND_SIGN_TARGET: path.resolve(target) } });
  const files = JSON.parse(json);
  if (!files.length) throw new Error(`No native code to sign in ${target}`);
  for (const { file, status } of files) {
    if (status === "Valid") continue;
    if (status !== "NotSigned") throw new Error(`Signature check failed for ${file}: ${status}`);
    childProcess.execFileSync(tool, [...args, file], { stdio: "inherit", windowsHide: true });
    childProcess.execFileSync(tool, ["verify", "/pa", "/tw", file], { stdio: "inherit", windowsHide: true });
  }
}

// NSIS invokes this entry point for its temporary uninstaller generator before executing it.
if (require.main === module) signPath(process.argv[2]);
module.exports = { signOptions, signPath };
