"""The orchestration core: tools, a blackboard, a deterministic run loop, and a full trace."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union


@dataclass
class Tool:
    """A named callable the orchestrator can invoke. `fn` takes keyword args and returns a result."""
    name: str
    fn: Callable[..., Any]
    description: str = ""


@dataclass
class Step:
    """One planned tool invocation.

    args values may be literals or callables `f(blackboard) -> value`, so a step can pull inputs
    from the results of earlier steps. `out` is the blackboard key the result is stored under
    (defaults to the tool name).
    """
    tool: str
    args: Dict[str, Any] = field(default_factory=dict)
    out: str = ""


@dataclass
class TraceEntry:
    step: int
    tool: str
    inputs: Dict[str, Any]
    output_summary: str
    ok: bool
    out_key: str

    def to_dict(self) -> Dict[str, Any]:
        return {"step": self.step, "tool": self.tool, "inputs": self.inputs,
                "output": self.output_summary, "ok": self.ok, "out_key": self.out_key}


def _summarize(v: Any, limit: int = 120) -> str:
    if v is None:
        return "None"
    if isinstance(v, (list, tuple, set)):
        return f"{type(v).__name__}[{len(v)}]"
    if isinstance(v, dict):
        return f"dict{{{len(v)}}}"
    s = str(v).replace("\n", " ")
    return s[:limit] + ("…" if len(s) > limit else "")


class ToolError(Exception):
    pass


# a Planner is a callable(blackboard, orchestrator) -> Optional[Step]; returns None to stop.
Planner = Callable[[Dict[str, Any], "Orchestrator"], Optional[Step]]
MAX_STEPS = 1000  # runaway guard for dynamic planners


class Orchestrator:
    """Register tools, then run a fixed plan (list of Steps) or a dynamic Planner. Deterministic:
    the only nondeterminism possible is inside a tool you supply (e.g. a live LLM)."""

    def __init__(self, provider: Any = None, strict: bool = False):
        self.tools: Dict[str, Tool] = {}
        self.trace: List[TraceEntry] = []
        self.provider = provider
        self.strict = strict  # if True, a tool error raises instead of being logged and skipped

    # -- registration --------------------------------------------------------
    def register(self, name: str, fn: Callable[..., Any], description: str = "") -> "Orchestrator":
        self.tools[name] = Tool(name, fn, description)
        return self

    def tool(self, name: Optional[str] = None, description: str = ""):
        """Decorator: @orch.tool() registers the function as a tool."""
        def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
            self.register(name or fn.__name__, fn, description)
            return fn
        return deco

    # -- execution -----------------------------------------------------------
    def _resolve(self, args: Dict[str, Any], bb: Dict[str, Any]) -> Dict[str, Any]:
        return {k: (v(bb) if callable(v) else v) for k, v in args.items()}

    def _exec(self, idx: int, step: Step, bb: Dict[str, Any]) -> TraceEntry:
        if step.tool not in self.tools:
            raise ToolError(f"unknown tool: {step.tool!r} (registered: {sorted(self.tools)})")
        out_key = step.out or step.tool
        try:
            inputs = self._resolve(step.args, bb)
        except Exception as e:  # arg resolution failed
            if self.strict:
                raise
            return TraceEntry(idx, step.tool, {}, f"arg error: {e}", False, out_key)
        try:
            result = self.tools[step.tool].fn(**inputs)
        except Exception as e:
            if self.strict:
                raise ToolError(f"tool {step.tool!r} failed: {e}") from e
            return TraceEntry(idx, step.tool, inputs, f"error: {e}", False, out_key)
        bb[out_key] = result
        return TraceEntry(idx, step.tool, inputs, _summarize(result), True, out_key)

    def run(self, plan: Union[List[Step], Planner], blackboard: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run a fixed plan or a dynamic planner. Returns {blackboard, trace, ok, steps}."""
        bb: Dict[str, Any] = dict(blackboard or {})
        self.trace = []
        if isinstance(plan, list):
            for i, step in enumerate(plan):
                self.trace.append(self._exec(i, step, bb))
        else:
            i = 0
            while i < MAX_STEPS:
                step = plan(bb, self)
                if step is None:
                    break
                self.trace.append(self._exec(i, step, bb))
                i += 1
        return {"blackboard": bb, "trace": [e.to_dict() for e in self.trace],
                "ok": all(e.ok for e in self.trace), "steps": len(self.trace)}

    # -- reporting -----------------------------------------------------------
    def render_trace(self) -> str:
        lines = ["taskloom execution trace", "=" * 60]
        for e in self.trace:
            mark = "ok " if e.ok else "ERR"
            lines.append(f"  [{mark}] {e.step:>2}. {e.tool:<18} -> {e.out_key:<14} {e.output_summary}")
        lines.append("-" * 60)
        lines.append(f"  {len(self.trace)} step(s), "
                     f"{sum(1 for e in self.trace if e.ok)} ok, "
                     f"{sum(1 for e in self.trace if not e.ok)} failed")
        return "\n".join(lines)
