"""Lightweight repository secret scanner run by `just check`."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Private key header", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    (
        "Hardcoded live secret",
        re.compile(r"""(?i)\b(?:sk_live|pk_live|rk_live)_[0-9a-zA-Z]{16,}\b"""),
    ),
]

IGNORE_PATHS = {
    "scripts/secret_scan.py",
    "docs/openapi.json",
    "backend/uv.lock",
    "frontend/package-lock.json",
}


def tracked_files(repo_root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    files: list[Path] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        if not rel or rel in IGNORE_PATHS:
            continue
        path = repo_root / rel
        if path.is_file():
            files.append(path)
    return files


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    findings: list[str] = []

    for path in tracked_files(repo_root):
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(repo_root).as_posix()
        for lineno, line in enumerate(content.splitlines(), start=1):
            for name, regex in PATTERNS:
                if regex.search(line):
                    findings.append(f"{rel}:{lineno}: {name}")

    if findings:
        print("Secret scan FAILED:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("Secret scan passed (0 findings).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
