"""Read-only reproducibility checks; never rewrites generated reports or registry."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lab import config
from lab.bundle import load_bundle
from lab.data import select_for_student
from lab.evaluate import evaluate
from lab.faults import make_fault
from lab.gate import decide
from lab.release import AUDIT_FIELDS


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    policy = config.load_policy()
    count = 0
    for path in sorted((ROOT / "submission/reports").glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        if "metrics" not in saved:
            continue
        bundle_path = Path(saved["bundle"]["path"])
        if not bundle_path.is_absolute():
            bundle_path = ROOT / bundle_path
        if not bundle_path.exists():
            # Reports may have been produced on another operating system.
            relative = saved["bundle"]["path"].replace("\\", "/")
            for marker in ("release/bundles/", "scratch/"):
                if marker in relative:
                    bundle_path = ROOT / relative[relative.index(marker):]
                    break
        bundle = load_bundle(bundle_path)
        assert bundle.digest == saved["bundle"]["digest"], path
        assert saved["student_id"] == config.student_id(), path
        dataset = "peak" if saved["run_label"] == "eval-peak" else "main"
        rows, version = select_for_student(config.student_id(), dataset)
        assert version == saved["dataset"]["version"], path
        rows = rows[:saved["dataset"]["n"]]
        replay = evaluate(bundle, rows, student_id=config.student_id(), dataset_version=version,
                          run_label="verification", judge_timeout=saved["dataset"]["judge_timeout"])
        assert replay["metrics"] == saved["metrics"], path
        assert len(replay["items"]) == len(saved["items"]), path
        for actual, original in zip(replay["items"], saved["items"]):
            assert {k: v for k, v in actual.items() if k != "trace_id"} == {
                k: v for k, v in original.items() if k != "trace_id"}, (path, actual["ticket_id"])
        print(f"REPRODUCIBLE {path.relative_to(ROOT)} ({len(rows)} tickets)")
        count += 1

    registry_path = ROOT / "release/registry.json"
    if registry_path.exists():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        for entry in registry["versions"]:
            assert load_bundle(ROOT / entry["bundle_path"]).digest == entry["digest"]
        assert registry["labels"]["production"] == 2
        print("REGISTRY: immutable digests match files; production = v2")
    audit_path = ROOT / "release/audit_log.jsonl"
    if audit_path.exists():
        actions = []
        for line in audit_path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            assert set(AUDIT_FIELDS) <= record.keys()
            actions.append(record["action"])
            if record["evidence"]:
                reports = {k: json.loads((ROOT / v).read_text(encoding="utf-8"))
                           for k, v in record["evidence"].items()}
                gate = decide(reports["baseline"]["metrics"], reports["candidate"]["metrics"], policy)
                assert all(reports["gate"][k] == v for k, v in gate.items())
                assert record["decision"] == gate["decision"]
                assert record["release_id"] == reports["gate"]["release_id"]
        required = ["paused", "promoted", "blocked", "override-promoted", "rolled-back"]
        assert actions[-5:] == required, actions
        print("AUDIT: all five required actions and gate evidence verified")
    hotfix = ROOT / "release/bundles/v3-hotfix.yaml"
    if hotfix.exists():
        expected, _ = make_fault(load_bundle(ROOT / "release/bundles/v2.yaml").data, config.student_id())
        assert load_bundle(hotfix).data == expected
        print("HOTFIX: matches make-fault for the student's MSSV")
    print(f"Verified {count} eval reports without changing any generated artifact.")


if __name__ == "__main__":
    main()
