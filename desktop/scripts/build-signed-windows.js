const { Arch, Platform, build } = require("electron-builder");
const { signPath } = require("./windows-sign");

// NSIS runs its temporary generator before electron-builder's normal uninstaller signing hook.
process.env.FREEHAND_SIGN_NODE = process.execPath;
build({
  targets: Platform.WINDOWS.createTarget(["nsis", "portable"], Arch.x64),
  publish: "never",
  config: {
    directories: { output: "dist/signed" },
    forceCodeSigning: true,
    win: {
      signExts: [".dll", ".pyd", ".node"],
      signtoolOptions: { signingHashAlgorithms: ["sha256"], sign: ({ path }) => signPath(path) },
    },
    nsis: { include: "scripts/sign-uninstaller-generator.nsh" },
    portable: { artifactName: "Freehand-${version}-windows-${arch}-portable.${ext}" },
  },
}).catch(error => { console.error(error.message); process.exitCode = 1; });
