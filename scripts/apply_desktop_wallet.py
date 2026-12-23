"""Normalize Windows line endings and apply the wallet patch strictly."""
from pathlib import Path
import re
import subprocess
import sys

source = Path(sys.argv[1]).resolve()
patch = Path(sys.argv[2]).resolve()
patch_content = patch.read_bytes().replace(b"\r\n", b"\n")
paths = re.findall(rb"^diff --git a/(\S+) b/", patch_content, re.MULTILINE)
if not paths:
    raise ValueError("No paths found in the Desktop wallet patch")
for name in paths:
    path = (source / name.decode("utf-8")).resolve()
    if not path.is_relative_to(source):
        raise ValueError(f"Patch path is outside the checkout: {path}")
    data = path.read_bytes()
    normalized = data.replace(b"\r\n", b"\n")
    if normalized != data:
        path.write_bytes(normalized)

for options in (["--check"], []):
    subprocess.run(["git", "apply", *options, "-"], input=patch_content, cwd=source, check=True)
