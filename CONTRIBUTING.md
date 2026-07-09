# Contributing to taskloom

taskloom stays small and deterministic on purpose. High-value contributions:
- **New planners** — alternative deterministic strategies (priority queues, dependency DAGs) that
  implement the `Planner` protocol `(blackboard, orchestrator) -> Optional[Step]`.
- **Trace exporters** — render the execution trace to OTel spans, JSON logs, or a timeline.
- **Provider adapters** — additional local-model backends behind the `complete()` interface.

## Ground rules
- **Determinism is the product.** No orchestration path may depend on wall-clock, randomness, or a
  network call. Anything nondeterministic goes behind a provider and stays in ONE isolated step.
- **Zero runtime deps.** Stdlib only.
- **Tests required.** Add a case proving determinism (same input → identical trace).

```bash
pip install -e ".[dev]"
pytest -q
taskloom demo --twice   # must print: traces identical across two runs -> True
```

Ideas/design: [Discussions](https://github.com/cognis-digital/taskloom/discussions).
