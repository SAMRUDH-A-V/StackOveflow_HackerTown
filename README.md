# StackOveflow Hacker Town

Self-healing wireless mesh routing simulation for Hacker Town IEEE Week 2026, Track 1, PS 3 (The Self-Healing Mesh), team StackOverflow, BMSCE.

## Problem and approach

The project models a wireless mesh in which node or link failures can interrupt paths between a source and a gateway. `algo1.py`, `algo2.py`, and `algo3.py` calculate routes over the live graph and update their state when failures are handled or the topology is restored. The Tkinter application adds interactive node and link failures, local rerouting, traffic classes, and comparison views. The web view provides a second Three.js-based topology and failure demonstration.

The simulation measures route availability and packet outcomes as nodes fail, while also comparing latency, edge weight, distance, reroutes, and delivery-related metrics. These are simulated measurements rather than readings from physical radios or an energy meter.

## Algorithms

| Name | File | Class | Idea |
|---|---|---|---|
| CW-BPR | `algo1.py` | `CriticalityWeightedBackupParentRouting` | Criticality-weighted backup-parent selection and edge-cost routing around failed nodes or links. |
| HLR | `algo2.py` | `AdaptiveHeartbeatLocalRepair` | Adaptive heartbeat scheduling with local repair and route updates after failures. |
| PAGD | `algo3.py` | `PriorityAwareGracefulDegradation` | Traffic-priority queues and cost scoring that degrade service while preserving critical packets. |

ACMRH and DAPR are not included in the table because `custom_algo1.py` and `custom_algo2.py` are not present. `main.py` and `index.html` contain references or demo implementations for those names, but they cannot be verified as standalone algorithm files in this checkout.

## Project structure

```text
README.md                 Project documentation and repository context.
main.py                   Tkinter topology editor and algorithm comparison app.
algo1.py                  CW-BPR routing implementation.
algo2.py                  HLR heartbeat and local-repair implementation.
algo3.py                  PAGD priority-aware routing implementation.
index.html                Three.js browser-based mesh and failure demo.
style.css                 Standalone CSS for web-interface styling.
tempCodeRunnerFile.py     Temporary VS Code runner artifact; not an application entry point.
.github/
  copilot-instructions.md Coding and interface guidance for GitHub Copilot.
```

## Graph and interface contract

The Python graph format is:

- `nodes`: a mapping keyed by node ID, with node attributes in the mapped dictionaries.
- `edges`: a list of dictionaries containing `u`, `v`, and `params`.
- Each `params` dictionary may contain `weight`, `distance`, `latency`, `utilization`, `bandwidth` or `capacity`, and optional `priority`.

Nodes may also use gateway markers such as `is_gateway` or `role="gateway"` where supported by an algorithm.

Every standalone algorithm exposes the alias `Algorithm` and these shared methods:

```text
route(source, destination=None, packet=None)
get_next_hop(source, destination=None, packet=None)
handle_failure(node=None, link=None)
restore(node=None, link=None)
record_packet_result(delivered, critical=False, latency=0.0,
                      hops=0.0, battery_consumed=0.0, control_events=0)
get_metrics()
```

`route(...)` returns a list of node IDs for a live route, or `None` when no route is available. `get_next_hop(...)` returns the next node ID or `None`.

Algorithm files use 4-space indentation and Python standard-library imports unless an external dependency is explicitly added.

## How to run

No Python version is pinned; use Python 3. Tkinter is required for `main.py` and is normally included with desktop Python installations. The Python algorithm modules use only the standard library.

```bash
# Tkinter application
python main.py
```

`python main.py` currently imports `custom_algo1.py` and `custom_algo2.py`; both files are missing in this checkout, so the Tkinter app cannot complete startup until they are restored or the imports are changed.

There are no `__main__` standalone-test entry points in `algo1.py`, `algo2.py`, or `algo3.py`, so no standalone test commands are available for those files.

Serve the browser view with a local HTTP server:

```bash
# From the repository root
python -m http.server 8000
```

Open `http://localhost:8000/index.html`, or open `index.html` with VS Code Live Server. The web view loads Three.js from `unpkg.com`, so it needs internet access for that CDN.

## Features of the app

- **Network** tab for editing nodes and links and running route demonstrations.
- **Heartbeat** tab for heartbeat reachability, battery, priority, radio-range, and link-failure controls.
- **Load Algo Compare Demo** method (`load_algo_compare_demo()`), labeled **Preset 1** in the Tkinter toolbar, loads the comparison scenario.
- Traffic classes: `Critical`, `Standard`, and `Bulk`.
- **Fail Selected** and **Fail Random** controls for topology failure testing.
- **Reset Test** to restore the test state in the selected interface.
- **Algorithm Comparison** panel showing latency, edge weight, distance, and improvement versus a weight-shortest baseline.

The browser comparison also includes a weight-shortest baseline and separate route bars for the algorithms available in the demo.

## Adding a new algorithm

1. Create the algorithm file and expose a descriptive class plus `Algorithm = DescriptiveClass`.
2. Implement the shared `route`, `get_next_hop`, `handle_failure`, `restore`, `record_packet_result`, and `get_metrics` methods.
3. Register the new implementation in `_algorithm_specs()` in `main.py`.

Do not change the method names or return types on existing algorithm files; new algorithms should adapt to the graph and interface contract described above.

## Metrics

The standalone algorithms return these main metric names where applicable:

- `packets_sent`
- `packets_delivered`
- `packet_delivery_ratio`
- `critical_alert_survival_rate`
- `average_latency`
- `average_hops`
- `reroute_control_overhead`
- `control_events`
- `reroutes`
- `battery_consumed`
- `dropped_critical`
- `dropped_standard`
- `dropped_bulk`

The exact key set differs slightly: HLR includes `reroutes`, PAGD includes reroutes and traffic-drop counts, and CW-BPR does not include the reroutes or traffic-drop keys.

## Limitations

- Radio behavior and energy use are simulated. Latency and energy values are estimates, not physical radio measurements.
- DAPR in the browser implementation creates only new links from supplied candidates or explicit physical coordinates within its radio range.
- Reference coefficients and thresholds such as DAPR weights and hysteresis are fixed or normalized in the demo, rather than calibrated from hardware data.
- The Tkinter app imports missing `custom_algo1.py` and `custom_algo2.py`; no ACMRH or DAPR implementation file could be verified.
- The web view may require a local server and network access to load its Three.js CDN dependencies.

## Team

- Samrudh A V
- Sai Chiranth M

Both members are 2nd year CSE students, BMSCE.

## Changes and verification

- Rewrote [README.md](README.md) to match the files that exist in this checkout.
- Added [.github/copilot-instructions.md](.github/copilot-instructions.md).
- Verified the three existing Python algorithm files and their shared interfaces.
- Could not verify standalone test commands, ACMRH, or DAPR source files because `custom_algo*.py` and `cutom_algo*.py` files do not exist.
- Could not run `python main.py` because the referenced custom algorithm modules are missing.
