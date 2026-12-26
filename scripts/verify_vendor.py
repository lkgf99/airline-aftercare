import hashlib
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1] / "vendor" / "tau2"
    manifest = json.loads((root / "UPSTREAM.json").read_text(encoding="utf-8"))
    for item in manifest["unmodified_files"]:
        if hashlib.sha256((root / item["path"]).read_bytes()).hexdigest() != item["sha256"]:
            raise SystemExit("Modified upstream file: " + item["path"])
    print(f"Verified {len(manifest['unmodified_files'])} unmodified files at {manifest['commit']}")


if __name__ == "__main__":
    main()
