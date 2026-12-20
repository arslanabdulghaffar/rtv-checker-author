"""Freeze or verify the initial handoff files; this is not a scientific grading tool."""

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXCLUDED = {"SHA256SUMS", "PACKAGE.sha256"}
IGNORED = {".git", "__pycache__", ".pytest_cache", ".venv"}


def files():
    result = []
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if any(part in IGNORED for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError("Package symlinks are prohibited")
        if path.is_file() and relative.as_posix() not in EXCLUDED:
            if path.stat().st_size > 5_000_000:
                raise ValueError("File exceeds the handoff size limit: " + str(relative))
            result.append(path)
    return result


def manifest():
    return "".join(
        hashlib.sha256(path.read_bytes()).hexdigest()
        + "  "
        + path.relative_to(ROOT).as_posix()
        + "\n"
        for path in files()
    ).encode()


def main(freeze=False):
    raw = manifest()
    digest = hashlib.sha256(raw).hexdigest()
    expected = (digest + "  SHA256SUMS\n").encode()
    if freeze:
        (ROOT / "SHA256SUMS").write_bytes(raw)
        (ROOT / "PACKAGE.sha256").write_bytes(expected)
    elif (ROOT / "SHA256SUMS").read_bytes() != raw or (
        ROOT / "PACKAGE.sha256"
    ).read_bytes() != expected:
        raise ValueError("Handoff files changed or files were added/removed")
    print(digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--freeze", action="store_true", help="Arslan: create a new reviewed handoff version"
    )
    main(parser.parse_args().freeze)
