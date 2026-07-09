"""taskloom CLI — a runnable demo of deterministic, traced orchestration.

    taskloom demo            run a sample triage pipeline and print the full execution trace
    taskloom demo --json     machine-readable result + trace
    taskloom demo --twice    prove determinism: run twice, confirm identical traces
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from . import __version__
from .core import Orchestrator
from .planner import Plan
from .llm import DeterministicProvider

# a tiny bundled "alert feed" so the demo runs offline with zero setup
_ALERTS = [
    {"id": 1, "sev": "high", "kind": "c2_beacon", "text": "Outbound beacon to 203.0.113.10 every 60s (Cobalt Strike JARM)."},
    {"id": 2, "sev": "low", "kind": "scan", "text": "Port scan from 198.51.100.4 across 1024 ports."},
    {"id": 3, "sev": "critical", "kind": "cred_access", "text": "LSASS memory read by non-system process; possible credential dump."},
    {"id": 4, "sev": "medium", "kind": "persistence", "text": "New Run key added under CurrentVersion\\Run pointing to temp."},
    {"id": 5, "sev": "high", "kind": "c2_beacon", "text": "Second host beaconing to 203.0.113.10; shared C2 infrastructure."},
]
_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _build() -> Orchestrator:
    orch = Orchestrator(provider=DeterministicProvider())

    @orch.tool(description="load the alert feed")
    def load():
        return list(_ALERTS)

    @orch.tool(description="keep alerts at or above a severity")
    def triage(alerts, min_sev="high"):
        cut = _ORDER.get(min_sev, 1)
        return sorted((a for a in alerts if _ORDER.get(a["sev"], 9) <= cut),
                      key=lambda a: _ORDER.get(a["sev"], 9))

    @orch.tool(description="count alerts by kind")
    def group(alerts):
        out = {}
        for a in alerts:
            out[a["kind"]] = out.get(a["kind"], 0) + 1
        return out

    @orch.tool(description="summarize the triaged alerts (deterministic extractive)")
    def summarize(alerts, query="what is the top threat?"):
        ctx = [a["text"] for a in alerts]
        return orch.provider.complete(query, ctx, max_sentences=2)

    return orch


def _run_demo():
    orch = _build()
    # fixed plan: load -> triage(high+) -> group + summarize off the triaged set
    plan = (Plan()
            .step("load", out="alerts")
            .step("triage", out="hot", alerts=lambda bb: bb["alerts"], min_sev="high")
            .step("group", out="by_kind", alerts=lambda bb: bb["hot"])
            .step("summarize", out="answer", alerts=lambda bb: bb["hot"],
                  query="what is the most severe threat and is it correlated?"))
    result = orch.run(plan)
    return orch, result


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="taskloom",
        description="Deterministic, auditable multi-agent orchestration.")
    p.add_argument("--version", action="version", version=f"taskloom {__version__}")
    sub = p.add_subparsers(dest="cmd")
    pd = sub.add_parser("demo", help="run the sample triage pipeline")
    pd.add_argument("--json", action="store_true")
    pd.add_argument("--twice", action="store_true", help="run twice and confirm identical traces")
    args = p.parse_args(argv)

    if args.cmd != "demo":
        p.print_help()
        return 0

    orch, result = _run_demo()
    if args.twice:
        orch2, result2 = _run_demo()
        same = result["trace"] == result2["trace"]
        print(f"determinism check: traces identical across two runs -> {same}")
        return 0 if same else 1
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(orch.render_trace())
        print("\nresult:")
        print(f"  hot alerts: {len(result['blackboard']['hot'])}")
        print(f"  by kind:    {result['blackboard']['by_kind']}")
        print(f"  summary:    {result['blackboard']['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
