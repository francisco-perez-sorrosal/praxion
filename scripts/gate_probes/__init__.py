"""Production-shaped liveness probes behind `scripts/check_gates_bite.py`.

The probes `check_gates_bite.py` runs, one module per gate, each exposing
`run(repo_root, env) -> Verdict`. Tests: a `test_<module>.py` beside each module that has
its own; `spawn_count.py` is covered by `test_observation.py`.
"""
