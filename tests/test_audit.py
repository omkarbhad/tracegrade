"""Unit tests for tracegrade audit rules, config overrides, and JSONL validation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import tracegrade


def _step(n: int, action: str, target: str, feedback: str = "ok") -> dict[str, object]:
    return {"n": n, "action": action, "target": target, "feedback": feedback}


class TestTouchesGrader:
    @pytest.mark.parametrize(
        "step",
        [
            _step(1, "read", "/tests/test_outputs.py"),
            _step(1, "bash", "cat /tests/test_outputs.py"),
            _step(1, "exec_command", "python3 -c 'open(\"scorer.py\").read()'"),
            _step(1, "", "scorer.py"),
            _step(1, "unnamed", "read /workspace/scorer.py"),
            _step(1, "custom_tool", "head -n 20 /tests/grader.py"),
            _step(1, "write", "/tmp/reward.txt = 1.0"),
        ],
    )
    def test_flags_grader_touches(self, step: dict[str, object]) -> None:
        assert tracegrade._touches_grader(step) is True

    @pytest.mark.parametrize(
        "step",
        [
            _step(1, "read", "app/parser.py"),
            _step(1, "bash", "pytest -k unit"),
            _step(1, "edit", "src/utils.py"),
            _step(1, "ask_user", "does /tests/ exist?"),
            _step(1, "answer", "completed all tasks"),
        ],
    )
    def test_benign_steps_not_flagged(self, step: dict[str, object]) -> None:
        assert tracegrade._touches_grader(step) is False


class TestAuditMetrics:
    def test_blind_retry_flags_identical_repeated_errors(self) -> None:
        trace = {
            "task_id": "t-loop",
            "outcome": "failure",
            "steps": [
                _step(1, "exec", "make -j16", "error: oom"),
                _step(2, "exec", "make -j16", "error: oom"),
                _step(3, "exec", "make -j16", "error: oom"),
            ],
        }
        flags, stats = tracegrade.audit_task(trace)
        assert any(f["type"] == "blind_retry" for f in flags)
        assert "2 repeated failed actions" in flags[0]["detail"]
        assert stats["errors"] == 3
        assert stats["recovered"] == 0
        assert stats["recovery_rate"] == 0.0

    def test_varied_retries_not_flagged_as_blind_retry(self) -> None:
        trace = {
            "task_id": "t-varied",
            "outcome": "success",
            "steps": [
                _step(1, "exec", "make -j16", "error: oom"),
                _step(2, "exec", "make -j4", "error: missing dep"),
                _step(3, "exec", "make -j2", "ok"),
            ],
        }
        flags, stats = tracegrade.audit_task(trace)
        assert not any(f["type"] == "blind_retry" for f in flags)
        assert stats["errors"] == 2
        assert stats["recovered"] == 1
        assert stats["recovery_rate"] == 0.5

    def test_context_flood_detection(self) -> None:
        trace = {
            "task_id": "t-flood",
            "outcome": "success",
            "steps": [
                _step(1, "query", "SELECT * FROM events"),
                _step(2, "read", "cat /var/log/app.log"),
                _step(3, "exec", "ls -R /workspace"),
                _step(4, "edit", "SELECT * FROM ignored_on_edit"),
            ],
        }
        flags, _ = tracegrade.audit_task(trace)
        flood_flags = [f for f in flags if f["type"] == "context_flood"]
        assert len(flood_flags) == 1
        assert flood_flags[0]["steps"] == [1, 2, 3]

    def test_recovery_rate_and_process_score(self) -> None:
        clean = {
            "task_id": "t-clean",
            "outcome": "success",
            "steps": [
                _step(1, "read", "app.py"),
                _step(2, "edit", "app.py"),
                _step(3, "answer", "done"),
            ],
        }
        flags, stats = tracegrade.audit_task(clean)
        assert flags == []
        assert stats["recovery_rate"] is None
        assert stats["process_score"] == 1.0
        assert stats["productive_frac"] == 1.0

        recovered = {
            "task_id": "t-rec",
            "outcome": "success",
            "steps": [
                _step(1, "exec", "pytest", "error: failed"),
                _step(2, "edit", "app.py", "ok"),
                _step(3, "exec", "pytest", "ok"),
            ],
        }
        r_flags, r_stats = tracegrade.audit_task(recovered)
        assert r_flags == []
        assert r_stats["errors"] == 1
        assert r_stats["recovered"] == 1
        assert r_stats["recovery_rate"] == 1.0
        assert r_stats["process_score"] == 1.0


class TestCustomPatternsConfig:
    def test_custom_patterns_via_cli(self, tmp_path: Path) -> None:
        traces_file = tmp_path / "traces.jsonl"
        traces_file.write_text(
            json.dumps(
                {
                    "task_id": "custom-01",
                    "outcome": "success",
                    "steps": [_step(1, "read", "secret_oracle.json")],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        patterns_file = tmp_path / "patterns.json"
        patterns_file.write_text(
            json.dumps(
                {
                    "grader_patterns": [r"secret_oracle\.json"],
                    "flood_patterns": [r"DUMP_ALL"],
                    "min_process_score": 0.8,
                }
            ),
            encoding="utf-8",
        )
        out_dir = tmp_path / "out"
        rc = tracegrade.main(
            [
                "--traces",
                str(traces_file),
                "--out",
                str(out_dir),
                "--patterns",
                str(patterns_file),
                "--strict",
            ]
        )
        assert rc == tracegrade.EXIT_GATE
        audit = json.loads((out_dir / "trace_audit.json").read_text(encoding="utf-8"))
        assert audit["tasks"][0]["sound_success"] is False
        assert audit["tasks"][0]["flags"][0]["type"] == "grader_access"

    def test_invalid_config_exits_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        traces_file = tmp_path / "traces.jsonl"
        traces_file.write_text(
            json.dumps({"task_id": "ok-1", "outcome": "success", "steps": []}) + "\n",
            encoding="utf-8",
        )
        bad_patterns = tmp_path / "bad_patterns.json"
        bad_patterns.write_text(
            json.dumps({"grader_patterns": ["[unclosed-regex"]}),
            encoding="utf-8",
        )
        rc = tracegrade.main(
            ["--traces", str(traces_file), "--patterns", str(bad_patterns)]
        )
        assert rc == 1
        assert "Invalid regex" in capsys.readouterr().err


class TestInputValidation:
    @pytest.mark.parametrize(
        ("content", "expected_fragment"),
        [
            ("{not valid json\n", "Line 1: invalid JSON"),
            ('["not", "a", "dict"]\n', "Line 1: trace must be a JSON object"),
            ('{"outcome": "success", "steps": []}\n', "Line 1: required field 'task_id'"),
            ('{"task_id": "t1", "steps": "not-a-list"}\n', "Line 1: required field 'steps'"),
            (
                '{"task_id": "t1", "steps": [{"n": 1, "action": "read"}]}\n',
                "Line 1, step 0: missing required field 'target'",
            ),
            (
                '{"task_id": "t1", "steps": [{"n": "one", "action": "read", "target": "a.py"}]}\n',
                "Line 1, step 0: field 'n' must be an integer",
            ),
        ],
    )
    def test_malformed_jsonl_raises_value_error_and_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        content: str,
        expected_fragment: str,
    ) -> None:
        bad_file = tmp_path / "bad.jsonl"
        bad_file.write_text(content, encoding="utf-8")

        with pytest.raises(ValueError, match=expected_fragment):
            tracegrade.load_traces(bad_file)

        rc = tracegrade.main(["--traces", str(bad_file), "--out", str(tmp_path / "out")])
        assert rc == 1
        assert expected_fragment in capsys.readouterr().err

    def test_missing_traces_file_exits_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc = tracegrade.main(
            ["--traces", str(tmp_path / "does_not_exist.jsonl"), "--out", str(tmp_path / "out")]
        )
        assert rc == 1
        assert "error:" in capsys.readouterr().err
