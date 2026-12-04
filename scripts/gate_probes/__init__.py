"""Production-shaped liveness probes behind `scripts/check_gates_bite.py`.

The probes `check_gates_bite.py` runs, one module per gate, each exposing
`run(repo_root, env) -> Verdict`. Tests: one `test_<module>.py` beside each module.
"""
