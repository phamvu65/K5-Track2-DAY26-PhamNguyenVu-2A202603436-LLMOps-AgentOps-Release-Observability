import json
import math

import pytest

from lab.bundle import compute_digest, save_bundle
from lab.drift import psi
from lab.gate import QUALITY_CHECKS, REQUIRED_METRICS, decide
from lab.registry import LocalRegistry
from lab.release import AUDIT_FIELDS, decide_and_record


def test_digest_nested_order_and_descriptive_fields():
    a = {"model": "logix-mini", "params": {"b": 2, "a": {"z": 3, "x": 4}}, "prompt": "Xin chào"}
    b = {"prompt": "Xin chào", "params": {"a": {"x": 4, "z": 3}, "b": 2}, "model": "logix-mini",
         "name": "renamed", "description": "new", "commit_message": "metadata only"}
    assert compute_digest(a) == compute_digest(b)
    for field, value in (("model", "other"), ("prompt", "other"), ("params", {}), ("tools", [])):
        assert compute_digest({**a, field: value}) != compute_digest(a)
    assert compute_digest({}) != compute_digest({"tools": None})


@pytest.mark.parametrize("side", ["baseline", "candidate"])
@pytest.mark.parametrize("key", REQUIRED_METRICS)
@pytest.mark.parametrize("missing", [True, False])
def test_gate_missing_evidence_overrides_quality_failure(policy, metrics, side, key, missing):
    pair = {"baseline": metrics(), "candidate": metrics(tool_error_rate=1)}
    if missing:
        del pair[side][key]
    else:
        pair[side][key] = None
    result = decide(**pair, policy=policy)
    assert result["decision"] == "INCONCLUSIVE"
    assert any(f"{side}.{key}" in reason for reason in result["reasons"])


@pytest.mark.parametrize("side", ["baseline", "candidate"])
@pytest.mark.parametrize("updates", [{"n": 14}, {"judge_coverage": 0.89}, {"score": float("nan")},
                                     {"cost_per_item_usd": float("inf")}])
def test_gate_insufficient_or_invalid_evidence(policy, metrics, side, updates):
    pair = {"baseline": metrics(), "candidate": metrics()}
    pair[side].update(updates)
    assert decide(**pair, policy=policy)["decision"] == "INCONCLUSIVE"


@pytest.mark.parametrize("key", ["cost_per_item_usd", "p95_latency_ms"])
@pytest.mark.parametrize("value", [0, -1])
def test_gate_invalid_denominator(policy, metrics, key, value):
    assert decide(metrics(**{key: value}), metrics(), policy)["decision"] == "INCONCLUSIVE"


def test_gate_all_five_failures_are_reported(policy, metrics):
    base = metrics()
    cand = metrics(json_valid_rate=0.8, tool_error_rate=0.2, score=base["score"] - 0.1,
                   p95_latency_ms=base["p95_latency_ms"] * 1.4,
                   cost_per_item_usd=base["cost_per_item_usd"] * 2.1)
    result = decide(base, cand, policy)
    assert result["decision"] == "FAIL"
    assert [c["name"] for c in result["checks"]] == list(QUALITY_CHECKS)
    assert len(result["reasons"]) == 5


def test_gate_boundary_is_inclusive_and_drop_is_relative(policy, metrics):
    base = metrics(score=0.95)
    cand = metrics(n=15, judge_coverage=0.9, score=0.93, json_valid_rate=0.95, tool_error_rate=0.05,
                   p95_latency_ms=base["p95_latency_ms"] * 1.3,
                   cost_per_item_usd=base["cost_per_item_usd"] * 2)
    assert decide(base, cand, policy)["decision"] == "PASS"
    cand["score"] = 0.92
    assert decide(base, cand, policy)["decision"] == "FAIL"


def release_args(tmp_path, policy):
    reg = LocalRegistry(tmp_path / "registry.json")
    baseline = save_bundle({"model": "logix-mini", "prompt": "baseline"}, tmp_path / "v1.yaml")
    candidate = save_bundle({"model": "logix-mini", "prompt": "candidate"}, tmp_path / "v2.yaml")
    entry = reg.register(baseline)
    reg.set_label(entry["version"])
    return dict(release_id="rel-own-test", candidate=candidate, baseline_entry=entry, registry=reg,
                audit_path=tmp_path / "audit.jsonl", policy=policy, dataset_version="ds-test",
                evidence={"gate": "gate.json"}, actor="tester")


@pytest.mark.parametrize("decision,action,production", [("PASS", "promoted", 2),
                          ("FAIL", "blocked", 1), ("INCONCLUSIVE", "paused", 1)])
def test_release_actions_audit_and_idempotent_registration(tmp_path, policy, decision, action, production):
    args = release_args(tmp_path, policy)
    result = decide_and_record(**args, gate_result={"decision": decision})
    assert set(AUDIT_FIELDS) <= result.keys()
    assert result["action"] == action
    assert result["production_version_after"] == production
    assert result["override"] is None
    assert json.loads(args["audit_path"].read_text()) == result
    assert len(args["registry"].state["versions"]) == 2
    decide_and_record(**args, gate_result={"decision": decision})
    assert len(args["registry"].state["versions"]) == 2
    assert len(args["audit_path"].read_text().splitlines()) == 2


@pytest.mark.parametrize("decision", ["PASS", "FAIL", "INCONCLUSIVE"])
@pytest.mark.parametrize("invalid", [{}, {"name": "unapproved"}, {"reason": " "}, {"ticket": ""},
                                    {"ticket": 123}, {"reason": None}])
def test_release_invalid_override_never_promotes_or_writes_audit(tmp_path, policy, decision, invalid):
    args = release_args(tmp_path, policy)
    override = {"name": "emergency-promotion-v1", "reason": "urgent", "ticket": "INC-1"}
    override = {} if not invalid else {**override, **invalid}
    with pytest.raises(ValueError):
        decide_and_record(**args, gate_result={"decision": decision}, override=override)
    assert args["registry"].by_label()["version"] == 1
    assert not args["audit_path"].exists()


@pytest.mark.parametrize("decision", ["FAIL", "INCONCLUSIVE"])
def test_release_override_keeps_gate_decision_and_evidence(tmp_path, policy, decision):
    args = release_args(tmp_path, policy)
    override = {"name": "emergency-promotion-v1", "reason": "urgent", "ticket": "INC-1"}
    result = decide_and_record(**args, gate_result={"decision": decision}, override=override)
    assert result["action"] == "override-promoted"
    assert result["decision"] == decision
    assert result["override"] == override and result["evidence"] == args["evidence"]
    assert args["registry"].by_label()["version"] == 2


def test_drift_handles_missing_categories_and_zero_bins():
    expected, actual = {"a": 1.0, "b": 0}, {"c": 1.0}
    assert psi(expected, expected) == 0
    assert psi(expected, actual) == pytest.approx(2 * (1 - 1e-4) * math.log(1e4))
    assert psi(expected, actual) == pytest.approx(psi(actual, expected))
    assert psi({}, {}) == 0
