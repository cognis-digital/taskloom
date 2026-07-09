"""Two ways to describe a plan: a fixed `Plan` (a fluent list of steps) or a `RulePlanner`
(fire steps when blackboard conditions hold). Both are deterministic and fully traced."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Union

from .core import Step


class Plan(list):
    """A fixed, ordered plan. `Plan` IS a list of Steps, so pass it straight to Orchestrator.run.

    >>> Plan().step("retrieve", query="c2").step("summarize", out="answer", ids=lambda bb: bb["retrieve"])
    """

    def step(self, tool: str, out: str = "", **args: Any) -> "Plan":
        self.append(Step(tool=tool, args=args, out=out))
        return self


@dataclass
class Rule:
    when: Callable[[Dict[str, Any]], bool]
    then: Union[Step, Callable[[Dict[str, Any]], Step]]
    once: bool = True  # fire at most once (prevents trivial infinite loops)


def rule(when: Callable[[Dict[str, Any]], bool],
         then: Union[Step, Callable[[Dict[str, Any]], Step]], once: bool = True) -> Rule:
    """Build a rule: when `when(blackboard)` is true, run `then` (a Step or a factory of one)."""
    return Rule(when, then, once)


class RulePlanner:
    """A deterministic dynamic planner. On each tick it evaluates rules in order and fires the
    first eligible one whose condition holds; when none fire, the run stops. Rule order and the
    once-flag make the sequence fully reproducible."""

    def __init__(self, rules: List[Rule]):
        self.rules = list(rules)
        self._fired: set = set()

    def __call__(self, bb: Dict[str, Any], orch: Any):
        for i, r in enumerate(self.rules):
            if r.once and i in self._fired:
                continue
            try:
                match = bool(r.when(bb))
            except Exception:
                match = False
            if match:
                self._fired.add(i)
                return r.then(bb) if callable(r.then) else r.then
        return None
