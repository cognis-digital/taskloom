"""Tests for taskloom: registration, fixed plans, rule planners, tracing, determinism, errors."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from taskloom import Orchestrator, Step, Plan, RulePlanner, rule, DeterministicProvider  # noqa: E402
from taskloom.cli import main, _run_demo  # noqa: E402


@pytest.fixture
def orch():
    o = Orchestrator()
    o.register("inc", lambda x: x + 1)
    o.register("double", lambda x: x * 2)
    o.register("boom", lambda: (_ for _ in ()).throw(ValueError("kaboom")))
    return o


class TestRegistration:
    def test_register_and_decorator(self):
        o = Orchestrator()
        o.register("a", lambda: 1)

        @o.tool()
        def b():
            return 2
        assert set(o.tools) == {"a", "b"}


class TestFixedPlan:
    def test_runs_in_order_and_chains(self, orch):
        plan = (Plan().step("inc", out="n", x=1).step("double", out="n2", x=lambda bb: bb["n"]))
        r = orch.run(plan)
        assert r["blackboard"]["n"] == 2 and r["blackboard"]["n2"] == 4
        assert r["ok"] and r["steps"] == 2

    def test_trace_records_every_step(self, orch):
        plan = Plan().step("inc", x=1)
        r = orch.run(plan)
        assert len(r["trace"]) == 1
        assert r["trace"][0]["tool"] == "inc" and r["trace"][0]["ok"]

    def test_out_key_defaults_to_tool_name(self, orch):
        r = orch.run(Plan().step("inc", x=5))
        assert r["blackboard"]["inc"] == 6


class TestErrors:
    def test_tool_error_logged_not_raised_by_default(self, orch):
        r = orch.run(Plan().step("boom"))
        assert r["ok"] is False
        assert r["trace"][0]["ok"] is False and "error" in r["trace"][0]["output"]

    def test_strict_raises(self):
        o = Orchestrator(strict=True)
        o.register("boom", lambda: (_ for _ in ()).throw(ValueError("x")))
        with pytest.raises(Exception):
            o.run(Plan().step("boom"))

    def test_unknown_tool_raises(self, orch):
        with pytest.raises(Exception):
            orch.run(Plan().step("nope"))


class TestRulePlanner:
    def test_fires_rules_by_condition(self, orch):
        planner = RulePlanner([
            rule(lambda bb: "n" not in bb, Step("inc", {"x": 10}, "n")),
            rule(lambda bb: bb.get("n") == 11, Step("double", {"x": lambda bb: bb["n"]}, "n2")),
        ])
        r = orch.run(planner)
        assert r["blackboard"]["n"] == 11 and r["blackboard"]["n2"] == 22
        assert r["steps"] == 2

    def test_stops_when_no_rule_fires(self, orch):
        planner = RulePlanner([rule(lambda bb: False, Step("inc", {"x": 1}))])
        r = orch.run(planner)
        assert r["steps"] == 0

    def test_once_prevents_infinite_loop(self, orch):
        planner = RulePlanner([rule(lambda bb: True, Step("inc", {"x": 1}), once=True)])
        r = orch.run(planner)
        assert r["steps"] == 1  # fires once then stops


class TestDeterminism:
    def test_same_inputs_same_trace(self):
        _, r1 = _run_demo()
        _, r2 = _run_demo()
        assert r1["trace"] == r2["trace"]
        assert r1["blackboard"]["by_kind"] == r2["blackboard"]["by_kind"]

    def test_provider_is_deterministic(self):
        p = DeterministicProvider()
        ctx = ["Beacon to a C2 server.", "A port scan happened.", "Credential dump via LSASS."]
        a = p.complete("c2 beacon threat", ctx, 2)
        b = p.complete("c2 beacon threat", ctx, 2)
        assert a == b and len(a) > 0


class TestDemoCli:
    def test_demo_runs(self):
        assert main(["demo"]) == 0

    def test_demo_twice_is_deterministic(self):
        assert main(["demo", "--twice"]) == 0

    def test_demo_json(self, capsys):
        main(["demo", "--json"])
        import json
        out = json.loads(capsys.readouterr().out)
        assert out["ok"] and out["steps"] == 4
