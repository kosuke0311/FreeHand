"""Refresh the offline browser bundle from an npm pack tarball. No npm installation in the app."""
import base64
import gzip
import hashlib
from pathlib import Path
import tarfile

VERSION = "12.4.1"
SHA512 = "8uCLCSeow+N6CrNzAB54lbNFipC1DOPXZeOTeSlfvJaNUohg0A9eebmJNxs4Ik/OyEDqmF2thvyCzkwkmNnTtg=="
WEB = Path(__file__).resolve().parents[1] / "src" / "freehand" / "web"


if __name__ == "__main__":
    path = Path(f"mermaid-{VERSION}.tgz")
    if hashlib.sha512(path.read_bytes()).digest() != base64.b64decode(SHA512):
        raise SystemExit(f"Expected the published tarball from npm pack mermaid@{VERSION} --ignore-scripts")
    with tarfile.open(path) as package:
        bundle = package.extractfile("package/dist/mermaid.min.js").read()
        (WEB / "mermaid.min.js.gz").write_bytes(gzip.compress(bundle, mtime=0))
        (WEB / "mermaid.LICENSE").write_bytes(package.extractfile("package/LICENSE").read())
