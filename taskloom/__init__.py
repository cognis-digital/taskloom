"""taskloom — deterministic, auditable multi-agent orchestration.

Register tools, describe a plan (fixed or rule-driven), and taskloom runs them in a single
deterministic loop that records every step to a full execution trace. Same inputs → same trace,
every time. The optional local-model step is the only place variability can enter, and it's
isolated behind a provider so the orchestration itself stays reproducible and reviewable.
"""
from .core import Orchestrator, Step, Tool, TraceEntry
from .planner import Plan, RulePlanner, rule
from .llm import DeterministicProvider, LocalModel

__version__ = "1.0.0"
__all__ = ["Orchestrator", "Step", "Tool", "TraceEntry", "Plan", "RulePlanner", "rule",
           "DeterministicProvider", "LocalModel"]
