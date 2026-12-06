#!/usr/bin/env python3
"""Public-file hygiene check, shared verbatim by tracegrade, lendbench and judgemeter.

Fails (exit 1) when a tracked public file contains:
  * an evaluation number (percentages, N/M ratios, metric = value, numeric
    confidence intervals, p-values, a "Headline results" section) in a doc;
  * a secret (API keys, tokens, private keys) or a personal email / phone
    number in any tracked text file.

Measured results belong in gitignored output folders (out/, results/), never in
docs. This file must be byte-identical in all three repos: when sibling
checkouts sit next to this repo, the script also fails if their copies differ.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIBLINGS = ("tracegrade", "lendbench", "judgemeter")
TEXT_SUFFIXES = {".md", ".py", ".toml", ".yaml", ".yml", ".txt", ".cfg", ".json", ".sh", ".example"}
SKIP_DIRS = {".git", ".venv", "__pycache__", "out", "results", "node_modules"}

EVAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("percentage", re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?%")),
    ("N/M ratio", re.compile(r"(?<![\w./])\d+/\d+(?![\w./])")),
    (
        "metric value",
        re.compile(
            r"(?:κ|(?<![-_])\b(?:kappa|pabak|ac1|tpr|tnr|recall|precision|accuracy|agreement|"
            r"pass(?:\^k)?[ _-]?rate|flip[ _-]?rate|f1|auc|psi|score)\b)"
            r"\s*(?:\([^)]*\))?\s*(?:is|of|was|=|:|≈|~|drops to)?\s*[-+]?\d*\.\d+",
            re.IGNORECASE,
        ),
    ),
    ("numeric interval", re.compile(r"[\[(]\s*[-+]?\d*\.\d+\s*[,–-]\s*[-+]?\d*\.\d+\s*[\])]")),
    ("p-value", re.compile(r"\bp\s*[<=>]\s*0?\.\d+", re.IGNORECASE)),
    ("results headline section", re.compile(r"^#+\s*(?:headline|results)\b", re.IGNORECASE)),
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("OpenAI-style key", re.compile(r"\bsk-(?:or-v1-|proj-|ant-)?[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("phone number", re.compile(r"(?<!\d)(?:\+\d{1,3}[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)")),
)
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ALLOWED_EMAIL = re.compile(r"@(?:users\.noreply\.github\.com|example\.(?:com|org))$", re.IGNORECASE)


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
        ).stdout.splitlines()
        paths = [ROOT / p for p in out]
    except (OSError, subprocess.SubprocessError):
        paths = [p for p in ROOT.rglob("*") if p.is_file()]
    return sorted(
        p for p in paths
        if p.is_file()
        and not SKIP_DIRS.intersection(p.relative_to(ROOT).parts)
        and (p.suffix in TEXT_SUFFIXES or p.name in {"Makefile", "Dockerfile", "LICENSE"})
    )


def is_public_doc(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    return rel.suffix == ".md" and (len(rel.parts) == 1 or rel.parts[0] == "docs")


def scan(path: Path) -> list[str]:
    rel = path.relative_to(ROOT)
    errors: list[str] = []
    checks = (EVAL_PATTERNS + SECRET_PATTERNS) if is_public_doc(path) else SECRET_PATTERNS
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return errors
    for no, line in enumerate(lines, start=1):
        for label, pat in checks:
            m = pat.search(line)
            if m:
                errors.append(f"{rel}:{no}: {label}: {m.group(0)!r}")
        for m in EMAIL.finditer(line):
            if not ALLOWED_EMAIL.search(m.group(0)):
                errors.append(f"{rel}:{no}: email address: {m.group(0)!r}")
    return errors


def drift() -> list[str]:
    me = Path(__file__).resolve()
    digest = hashlib.sha256(me.read_bytes()).hexdigest()
    errors = []
    for name in SIBLINGS:
        other = ROOT.parent / name / "scripts" / "check_hygiene.py"
        if other.resolve() != me and other.is_file():
            if hashlib.sha256(other.read_bytes()).hexdigest() != digest:
                errors.append(f"drift: {other} differs from this copy; keep all three identical")
    return errors


def main() -> int:
    files = tracked_files()
    errors = [e for f in files for e in scan(f)] + drift()
    for e in errors:
        print(f"HYGIENE FAIL {e}", file=sys.stderr)
    if errors:
        return 1
    docs = sum(is_public_doc(f) for f in files)
    print(f"HYGIENE OK: {len(files)} tracked text files scanned, {docs} public docs checked for eval numbers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
