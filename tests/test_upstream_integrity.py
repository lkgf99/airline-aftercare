import hashlib
import json

from aftercare.upstream import VENDOR


def test_vendored_files_match_recorded_hashes():
    manifest = json.loads((VENDOR / "UPSTREAM.json").read_text(encoding="utf-8"))
    assert manifest["commit"] == "9daa383b5fe51615248e320759c86a9e100ba5fa"
    for item in manifest["unmodified_files"]:
        assert hashlib.sha256((VENDOR / item["path"]).read_bytes()).hexdigest() == item["sha256"]
