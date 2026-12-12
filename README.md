# StackOveflow_HackerTown
Self-healing wireless mesh network simulation for Hacker Town IEEE Week 2026 (Track 1 – PS 3). Models multi-hop low-power sensor nodes, link loss, dynamic failure injection, local rerouting, and resilience metrics in Python.

...

## Standalone routing strategies

The workspace includes three standalone algorithm modules: `algo1.py`
(CW-BPR), `algo2.py` (HLR), and `algo3.py` (PAGD), plus `cutom_algo1.py`
(ACMRH), which composes those three strategies. They accept the graph shape
used by the editor (`nodes` keyed by node ID and `edges` containing `u`, `v`,
and optional `params`), either as keyword arguments or through an object with
`nodes` and `edges` attributes. Pass `gateways=[...]` when gateway nodes are
not marked with `is_gateway` or `role="gateway"`.

All modules expose `Algorithm` (and a descriptive class name), with a consistent
`route(source, destination=None, packet=None)`, `get_next_hop(...)`,
`handle_failure(node=None, link=None)`, `restore(...)`,
`record_packet_result(...)`, and `get_metrics()` interface. A route is a list of
node IDs, or `None` when there is no route. HLR and ACMRH expose heartbeat methods including `record_heartbeat(...)`,
`heartbeat_ack(...)`, and `check_heartbeats(...)`; PAGD and ACMRH provide
`enqueue_packet(...)`, `dequeue_packet(...)`, `classify(...)`, and
`retry_limit(...)`. ACMRH combines route scoring with a 0.92 route-retention
threshold and reports routing, repair, heartbeat, and traffic-drop metrics.

The current `main.py` is a Tkinter topology editor, not a simulator: it does not
define a packet loop, failure schedule, or metrics runner. These modules are
standalone and do not alter that editor; a simulation runner should call
`record_packet_result(...)` after processing each packet to populate comparable
metrics. The project report mentioned in the request was not present among the
workspace files, so the adapters use the graph structure actually present in
`main.py`.

The visual test panel lets users choose any of the four algorithms, select a
source and gateway, step sample traffic, inject selected or random node
failures, and reset the test without changing the canvas topology. The
displayed delivery and reroute values summarize those sample steps; packet
latency and energy are lightweight estimates based on edge weights and hop
count rather than a timed radio simulation.

Use **Load Algo Compare Demo** to append a Node 7-to-Core multipath scenario.
It adds only missing nodes and links, leaves existing positions and edge
parameters untouched, and supplies separate battery, criticality, child-slot,
queue/load, and traffic-class attributes to the routing strategies. The Traffic
selector can switch between node defaults, Critical, Standard, and Bulk packets.
