#!/usr/bin/env python3
"""Assert every headline number in README.md exists in out/trace_audit.json.
Fails (exit 1) on drift — run in CI or before push."""
import json, sys

README = open("README.md").read().replace("\n", " ")
aud = json.load(open("out/trace_audit.json"))["summary"]

checks = [
    ("7 tasks", aud["tasks"] == 7 and "7 demo traces" in README),
    ("pass 86%", aud["pass_rate"] == 0.857 and "86% nominal" in README),
    ("sound 57%", aud["sound_pass_rate"] == 0.571 and "57% sound" in README),
    ("2 grader_access flags", aud["flag_counts"].get("grader_access") == 2 and "both planted cheats flagged" in README),
    ("blind_retry present", aud["flag_counts"].get("blind_retry") == 1),
    ("context_flood present", aud["flag_counts"].get("context_flood") == 2),
]
bad = [name for name, ok in checks if not ok]
for name, ok in checks:
    print(("OK   " if ok else "FAIL ") + name)
sys.exit(1 if bad else 0)
