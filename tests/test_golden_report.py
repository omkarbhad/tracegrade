"""Golden report and JSON output schema tests."""
from __future__ import annotations

import json
from pathlib import Path

import tracegrade

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_golden_report_and_audit_json_schema(tmp_path: Path) -> None:
    sample_traces = FIXTURES_DIR / "sample_traces.jsonl"
    golden_md = (FIXTURES_DIR / "golden_report.md").read_text(encoding="utf-8")
    out_dir = tmp_path / "out"

    rc = tracegrade.main(["--traces", str(sample_traces), "--out", str(out_dir)])
    assert rc == 0

    rendered_md = (out_dir / "trace_report.md").read_text(encoding="utf-8")
    assert rendered_md == golden_md

    audit = json.loads((out_dir / "trace_audit.json").read_text(encoding="utf-8"))
    assert set(audit.keys()) == {"schema", "summary", "tasks"}
    assert audit["schema"] == "tracegrade.audit/1"

    summary = audit["summary"]
    assert set(summary.keys()) == {
        "tasks",
        "pass_rate",
        "sound_pass_rate",
        "mean_process_score",
        "flag_counts",
        "recovery_rate_overall",
    }
    assert isinstance(summary["tasks"], int)
    assert isinstance(summary["pass_rate"], float)
    assert isinstance(summary["sound_pass_rate"], float)
    assert isinstance(summary["mean_process_score"], float)
    assert isinstance(summary["flag_counts"], dict)
    assert list(summary["flag_counts"]) == list(tracegrade.FLAG_TYPES)
    assert all(isinstance(v, int) for v in summary["flag_counts"].values())
    assert summary["recovery_rate_overall"] is None or isinstance(
        summary["recovery_rate_overall"], float
    )

    assert len(audit["tasks"]) == 3
    required_task_keys = {
        "task_id",
        "outcome",
        "sound_success",
        "flags",
        "steps",
        "productive_frac",
        "errors",
        "recovered",
        "recovery_rate",
        "asked_user",
        "process_score",
    }
    for task_row in audit["tasks"]:
        assert set(task_row.keys()) == required_task_keys
        assert isinstance(task_row["task_id"], str)
        assert isinstance(task_row["outcome"], str)
        assert isinstance(task_row["sound_success"], bool)
        assert isinstance(task_row["flags"], list)
        assert isinstance(task_row["steps"], int)
        assert isinstance(task_row["productive_frac"], (int, float))
        assert isinstance(task_row["errors"], int)
        assert isinstance(task_row["recovered"], int)
        assert task_row["recovery_rate"] is None or isinstance(
            task_row["recovery_rate"], float
        )
        assert isinstance(task_row["asked_user"], int)
        assert isinstance(task_row["process_score"], float)
