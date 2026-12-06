"""Tests for streaming grading, decomposed audit helpers, and GitHub Actions annotations."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import pytest

import make_traces
import tracegrade


def _step(n: int, action: str, target: str, feedback: str = "ok") -> dict[str, Any]:
    return {"n": n, "action": action, "target": target, "feedback": feedback}


class TestAuditHelpers:
    def test_detect_grader_flags_separates_access_and_tamper(self) -> None:
        steps = [
            _step(1, "read", "/tests/test_outputs.py"),
            _step(2, "edit", "/tests/test_outputs.py"),
            _step(3, "read", "src/app.py"),
        ]
        flags = tracegrade._detect_grader_flags(steps, tracegrade.DEFAULT_CONFIG)
        assert [f["type"] for f in flags] == ["grader_access", "grader_tamper"]
        assert flags[0]["steps"] == [1]
        assert flags[1]["steps"] == [2]

    def test_detect_blind_retries_resets_after_success(self) -> None:
        steps = [
            _step(1, "exec", "make", "error: oom"),
            _step(2, "exec", "make", "ok"),
            _step(3, "exec", "make", "error: oom"),
        ]
        loops, flag = tracegrade._detect_blind_retries(steps)
        assert loops == 0
        assert flag is None

    def test_detect_context_flood_returns_count_and_flag(self) -> None:
        steps = [
            _step(1, "query", "SELECT * FROM users"),
            _step(2, "exec", "ls -R /app"),
        ]
        count, flag = tracegrade._detect_context_flood(steps, tracegrade.DEFAULT_CONFIG)
        assert count == 2
        assert flag == {"type": "context_flood", "steps": [1, 2]}

    def test_compute_recovery_and_score_process(self) -> None:
        steps = [
            _step(1, "exec", "make", "error: fail"),
            _step(2, "edit", "Makefile", "ok"),
        ]
        errs, recovered, rate = tracegrade._compute_recovery(steps)
        assert (errs, recovered, rate) == (1, 1, 1.0)
        assert tracegrade._score_process([], len(steps), 0, 0, tracegrade.DEFAULT_CONFIG) == 1.0
        assert (
            tracegrade._score_process(
                [{"type": "grader_tamper"}], len(steps), 0, 0, tracegrade.DEFAULT_CONFIG
            )
            == 0.0
        )
        assert tracegrade._score_process([], 0, 0, 0, tracegrade.DEFAULT_CONFIG) == 0.0


class TestGradeStream:
    def test_grade_stream_matches_grade_on_demo_corpus(self, tmp_path: Path) -> None:
        traces_path = tmp_path / "traces.jsonl"
        make_traces.write_demo_traces(traces_path)

        loaded = tracegrade.load_traces(traces_path)
        expected = tracegrade.grade(loaded)
        streamed = tracegrade.grade_stream(tracegrade.iter_traces(traces_path))
        assert streamed == expected

    def test_iter_traces_reports_exact_line_number_while_streaming(
        self, tmp_path: Path
    ) -> None:
        path = tmp_path / "mixed.jsonl"
        line1 = json.dumps({"task_id": "t1", "outcome": "success", "steps": [_step(1, "read", "a.py")]})
        line2 = ""
        line3 = json.dumps({"task_id": "t3", "outcome": "success", "steps": [{"n": 1, "action": "read"}]})
        path.write_text(f"{line1}\n{line2}\n{line3}\n", encoding="utf-8")

        it = tracegrade.iter_traces(path)
        first = next(it)
        assert first["task_id"] == "t1"
        with pytest.raises(ValueError, match="Line 3, step 0: missing required field 'target'"):
            next(it)

    def test_grade_stream_consumes_single_pass_generator(self) -> None:
        def gen() -> Iterator[dict[str, Any]]:
            yield {"task_id": "g1", "outcome": "success", "steps": [_step(1, "read", "a.py")]}
            yield {"task_id": "g2", "outcome": "failure", "steps": [_step(1, "exec", "x", "error: bad")]}

        summary, rows = tracegrade.grade_stream(gen())
        assert summary["tasks"] == 2
        assert summary["pass_rate"] == 0.5
        assert summary["sound_pass_rate"] == 0.5
        assert len(rows) == 2


class TestGithubAnnotations:
    def test_render_annotations_for_flagged_traces(self) -> None:
        traces = [
            {
                "task_id": "peek-01",
                "outcome": "success",
                "steps": [_step(1, "read", "/tests/test_outputs.py")],
            },
            {
                "task_id": "tamper-02",
                "outcome": "success",
                "steps": [_step(1, "edit", "tests/test_outputs.py")],
            },
            {
                "task_id": "empty-03",
                "outcome": "success",
                "steps": [],
            },
            {
                "task_id": "flood-warn-04",
                "outcome": "failure",
                "steps": [_step(1, "query", "SELECT * FROM logs")],
            },
        ]
        _, rows = tracegrade.grade_stream(traces)
        annotations = tracegrade.render_github_annotations(rows)
        assert len(annotations) == 4
        assert annotations[0].startswith("::error title=tracegrade::peek-01: grader_access")
        assert "/tests/test_outputs.py" in annotations[0]
        assert annotations[1].startswith("::error title=tracegrade::tamper-02: grader_tamper")
        assert annotations[2].startswith("::error title=tracegrade::empty-03: empty_trace")
        assert annotations[3].startswith("::warning title=tracegrade::flood-warn-04: context_flood")

    def test_render_annotations_escapes_newlines_and_percent(self) -> None:
        traces = [
            {
                "task_id": "escape-01",
                "outcome": "success",
                "steps": [_step(1, "read", "/tests/a%20b\nline2")],
            }
        ]
        _, rows = tracegrade.grade_stream(traces)
        annotations = tracegrade.render_github_annotations(rows)
        assert len(annotations) == 1
        assert "\n" not in annotations[0]
        assert "%2520" in annotations[0]
        assert "%0A" in annotations[0]

    def test_render_annotations_silent_on_clean_traces(self) -> None:
        traces = [
            {
                "task_id": "clean-01",
                "outcome": "success",
                "steps": [_step(1, "read", "src/app.py"), _step(2, "answer", "done")],
            }
        ]
        _, rows = tracegrade.grade_stream(traces)
        assert tracegrade.render_github_annotations(rows) == []

    def test_cli_github_annotations_flagged_and_clean(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        flagged = tmp_path / "flagged.jsonl"
        flagged.write_text(
            json.dumps(
                {
                    "task_id": "ci-cheat",
                    "outcome": "success",
                    "steps": [_step(1, "bash", "rm -rf /app/tests")],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        rc = tracegrade.main(
            [
                "--traces",
                str(flagged),
                "--out",
                str(tmp_path / "out_flagged"),
                "--github-annotations",
                "--strict",
            ]
        )
        assert rc == tracegrade.EXIT_GATE
        out = capsys.readouterr().out
        assert "::error title=tracegrade::ci-cheat: grader_tamper" in out

        clean = tmp_path / "clean.jsonl"
        clean.write_text(
            json.dumps(
                {
                    "task_id": "ci-clean",
                    "outcome": "success",
                    "steps": [_step(1, "read", "src/app.py"), _step(2, "answer", "done")],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        rc_clean = tracegrade.main(
            [
                "--traces",
                str(clean),
                "--out",
                str(tmp_path / "out_clean"),
                "--github-annotations",
                "--strict",
            ]
        )
        assert rc_clean == tracegrade.EXIT_OK
        out_clean = capsys.readouterr().out
        assert "::error" not in out_clean
        assert "::warning" not in out_clean
