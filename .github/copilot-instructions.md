# Copilot project instructions

## Purpose

This repository is a self-healing wireless mesh routing simulation for Hacker Town IEEE Week 2026, Track 1, PS 3, team StackOverflow, BMSCE. The existing standalone algorithms are CW-BPR (`algo1.py`), HLR (`algo2.py`), and PAGD (`algo3.py`).

## Shared Algorithm interface

Use `Algorithm = DescriptiveClass` and implement:

- `route(source, destination=None, packet=None) -> list | None`
- `get_next_hop(source, destination=None, packet=None)`
- `handle_failure(node=None, link=None)`
- `restore(node=None, link=None)`
- `record_packet_result(delivered, critical=False, latency=0.0, hops=0.0, battery_consumed=0.0, control_events=0)`
- `get_metrics()`

Do not change the interface of existing algorithm files.

## Graph format

Use `nodes` as a mapping of node IDs to attributes and `edges` as a list of `{"u": id, "v": id, "params": {...}}`. Edge parameters may include `weight`, `distance`, `latency`, `utilization`, `bandwidth` or `capacity`, and optional `priority`.

## Conventions

- Use 4-space indentation in Python algorithm files.
- Prefer the Python standard library; no dependency is required by `algo1.py`, `algo2.py`, or `algo3.py`.
- Register implementations in `_algorithm_specs()` in `main.py`.
- Preserve existing method names and route return values: list of node IDs or `None`.
- Keep radio, latency, and energy behavior clearly identified as simulated estimates.

## Run and test

- Python version is not pinned; use Python 3.
- Run the Tkinter app with `python main.py`.
- `main.py` currently references missing `custom_algo1.py` and `custom_algo2.py`.
- The three algorithm files have no standalone `__main__` test entry points.
- Serve the web view with `python -m http.server 8000`, then open `http://localhost:8000/index.html`.
