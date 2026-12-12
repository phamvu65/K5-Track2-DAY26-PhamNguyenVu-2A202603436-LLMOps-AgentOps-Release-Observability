"""Publish only selected synthetic lab traces and export their real server observations."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langfuse import get_client

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("trace_ids", nargs="+")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    lf = get_client()
    project = lf.api.projects.get().data[0]
    start = datetime(2026, 12, 12, tzinfo=timezone.utc)
    for trace_id in args.trace_ids:
        observations = lf.api.observations.get_many(
            trace_id=trace_id, from_start_time=start, to_start_time=datetime.now(timezone.utc),
            limit=1000, fields="core,basic,usage,metadata,io,model")
        assert observations.data, f"No server observations for {trace_id}"
        root = next((o for o in observations.data if not o.parent_observation_id), observations.data[-1])
        # Attach a labelled sharing span; do not alter any model/tool/evaluation result.
        with lf.start_as_current_observation(
            name="lab-evidence-sharing", as_type="span",
            trace_context={"trace_id": trace_id, "parent_span_id": root.id},
            metadata={"purpose": "Public evidence for Day26 synthetic-data lab"},
        ) as span:
            span.set_trace_as_public()
        lf.flush()
        scores = lf.api.scores_v3.get_many_v3(trace_id=trace_id, limit=100)
        payload = {"project_id": project.id, "trace_id": trace_id,
                   "observations": observations.model_dump(mode="json", by_alias=True),
                   "scores": scores.model_dump(mode="json", by_alias=True)}
        out = ROOT / "submission/evidence" / f"trace-{trace_id}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Published {trace_id}; exported {len(observations.data)} observations, {len(scores.data)} scores")
    lf.flush()


if __name__ == "__main__":
    main()
