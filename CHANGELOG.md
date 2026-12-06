# Changelog

All notable changes to `tracegrade` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `grader_tamper` flag for writes, edits, deletes, moves, and `chmod` on protected paths, including shell forms (`rm`, `mv`, `sed -i`, `>`/`>>`, `tee`, `cp` onto, `dd of=`).
- `empty_trace` flag: a pass with no steps is unsound, and `--strict` fails on zero tasks or any zero-step task.
- Top-level `"schema": "tracegrade.audit/1"` in `trace_audit.json`, with the output contract documented in `DESIGN.md`.
- Optional per-step `exit_code` field.
- Demo traces covering tampering, an honest `pytest` run, a `resolution` filename, retry grinding, and an empty trace.
- Immutable `AuditConfig` dataclass with `--patterns <path.json>` override support.
- Strict JSONL input boundary validation in `load_traces` with line-numbered errors and non-zero exit codes.
- `--strict` CLI mode and explicit exit-code contract (`0` clean, `1` input/config error, `2` usage error, `3` strict gate tripped).
- Full type annotations across `tracegrade.py` and `make_traces.py`.
- Packaging and developer workflow files (`pyproject.toml`, `Makefile`, `.github/workflows/ci.yml`, `LICENSE`, `DESIGN.md`).
- Automated test suite covering unit checks, core soundness claims, and golden report rendering (`tests/`).
- Documentation hygiene checker (`scripts/check_hygiene.py`).

### Changed
- Protected-path patterns are anchored to path-component starts and matched per path token; running the test suite is no longer flagged and `screen_resolution.yaml` no longer matches `solution`.
- `process_score` now costs `0.1` per process defect (blind-retry repeat or flooding step) instead of a length-normalised penalty, so the default `min_process_score` can fail a pass; integrity flags and empty traces fail soundness outright.
- Error detection is case-insensitive and recognises `Error:`, `<Name>Error:`, `fatal:`, tracebacks, and non-zero exit codes.
- `summary.flag_counts` always lists every flag class, with `0` for absent ones.
- `--strict` gate exit code is now `3`; `2` is left to argparse usage errors.
- Traces are streamed line by line instead of loaded into memory.
- Replaced `scripts/check_parity.py` with `scripts/check_hygiene.py`.
- Removed generated `out/` artifacts from version control and updated `.gitignore`.
- Rewrote `README.md` to document trace schema, output shapes, CLI contract, and ecosystem integration without hardcoded eval figures.

## [0.1.0] - 2026-12-01

### Added
- Initial stdlib-only trajectory auditor (`tracegrade.py`) with `grader_access`, `blind_retry`, `context_flood`, error recovery, and process score checks.
- Synthetic planted-exploit trace generator (`make_traces.py`).
