import { execFileSync } from "node:child_process";

const script = `
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path("extension")
if not (root / "manifest.json").is_file():
    raise SystemExit("Missing extension/manifest.json")
output = Path("leetcode-tracker-extension.zip")
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for file in sorted(root.rglob("*")):
        if file.is_file() and not file.is_symlink():
            archive.write(file, file.relative_to(root).as_posix())
with ZipFile(output) as archive:
    if archive.testzip() is not None or "manifest.json" not in archive.namelist():
        raise SystemExit("Invalid extension archive")
print(f"Created {output} ({output.stat().st_size:,} bytes)")
`;

// Python reads the builder from stdin, so no temporary script is left on disk.
const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
execFileSync(python, ["-"], { input: script, stdio: ["pipe", "inherit", "inherit"] });
