"""Adaptive Heartbeat Local Repair with Escalating Search (HLR)."""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def _graph_parts(graph: Any, nodes: Any, edges: Any) -> Tuple[Dict[Any, dict], List[dict]]:
    source_nodes = nodes
    source_edges = edges
    if source_nodes is None and graph is not None:
        if hasattr(graph, "nodes") and hasattr(graph, "edges"):
            source_nodes, source_edges = graph.nodes, graph.edges
        elif isinstance(graph, Mapping):
            source_nodes = graph
    normalized_nodes = {}
    if isinstance(source_nodes, Mapping):
        normalized_nodes = {
            key: value if isinstance(value, dict) else {}
            for key, value in source_nodes.items()
        }
    elif source_nodes is not None:
        try:
            normalized_nodes = {row[0]: dict(row[1]) for row in source_nodes(data=True)}
        except (TypeError, AttributeError, ValueError):
            normalized_nodes = {}
    normalized_edges = []
    if source_edges is not None:
        try:
            rows = source_edges(data=True) if callable(source_edges) else source_edges
            for row in rows:
                if isinstance(row, Mapping):
                    data = row.get("params", row.get("data", {}))
                    normalized_edges.append({
                        "u": row.get("u"), "v": row.get("v"),
                        "params": data if isinstance(data, dict) else {},
                    })
                elif len(row) >= 2:
                    data = row[2] if len(row) > 2 and isinstance(row[2], dict) else {}
                    normalized_edges.append({"u": row[0], "v": row[1], "params": data})
        except (TypeError, AttributeError):
            pass
    return normalized_nodes, normalized_edges


class AdaptiveHeartbeatLocalRepair:
    """Detect dead parents and search outward without requiring global flooding."""

    def __init__(
        self,
        graph: Any = None,
        gateways: Optional[Iterable[Any]] = None,
        *,
        nodes: Any = None,
        edges: Any = None,
        backup_parent: Optional[Mapping[Any, Any]] = None,
        parent: Optional[Mapping[Any, Any]] = None,
        missed_heartbeats: int = 3,
        heartbeat_interval: float = 0.5,
        min_heartbeat_interval: float = 0.25,
        max_heartbeat_interval: float = 3.0,
        max_search_hops: int = 5,
        **options: Any,
    ) -> None:
        self.nodes, self.edges = _graph_parts(graph, nodes, edges)
        self.gateways = set(gateways or ())
        if not self.gateways:
            self.gateways = {
                key for key, data in self.nodes.items()
                if data.get("is_gateway") or str(data.get("role", "")).lower() == "gateway"
            }
        self.primary_parent = dict(parent or {})
        self.backup_parent = dict(backup_parent or {})
        self.missed_limit = max(1, int(missed_heartbeats))
        self.base_interval = max(0.001, _number(heartbeat_interval, 0.5))
        self.min_interval = max(0.001, _number(min_heartbeat_interval, 0.25))
        self.max_interval = max(self.min_interval, _number(max_heartbeat_interval, 3.0))
        self.max_search_hops = max(1, int(max_search_hops))
        self.options = options
        self._failed_nodes: Set[Any] = set()
        self._failed_edges: Set[frozenset] = set()
        self._misses: Dict[Tuple[Any, Any], int] = defaultdict(int)
        self._last_ack: Dict[Tuple[Any, Any], float] = {}
        self._sleeping: Set[Any] = set()
        self._routes: Dict[Any, List[Any]] = {}
        self._reroutes = 0
        self._control_events = 0
        self._packets_sent = self._packets_delivered = 0
        self._critical_sent = self._critical_delivered = 0
        self._latencies: List[float] = []
        self._hops: List[float] = []
        self._battery_consumed = 0.0
        for child, p in self.primary_parent.items():
            self._last_ack[(child, p)] = time.monotonic()

    def _up(self, node: Any) -> bool:
        data = self.nodes.get(node, {})
        return (
            node not in self._failed_nodes
            and data.get("alive", data.get("active", True)) is not False
            and str(data.get("status", "up")).lower() not in ("down", "failed", "dead")
            and _number(data.get("battery", data.get("energy", 1.0)), 1.0) > 0
        )

    def _adjacency(self) -> Dict[Any, list]:
        result = defaultdict(list)
        for edge in self.edges:
            u, v = edge.get("u"), edge.get("v")
            data = edge.get("params", edge.get("data", {}))
            if not isinstance(data, dict):
                data = {}
            if u not in self.nodes or v not in self.nodes or not self._up(u) or not self._up(v):
                continue
            if frozenset((u, v)) in self._failed_edges:
                continue
            if data.get("active", data.get("up", True)) is False:
                continue
            if str(data.get("status", "up")).lower() in ("down", "failed"):
                continue
            result[u].append(v)
            result[v].append(u)
        return result

    def heartbeat_interval(self, node: Any) -> float:
        data = self.nodes.get(node, {})
        battery = max(0.0, _number(data.get("battery", data.get("energy", 1.0)), 1.0))
        maximum = max(0.001, _number(data.get("initial_battery", data.get("initial_energy", 1.0)), 1.0))
        ratio = min(1.0, battery / maximum)
        criticality = min(1.0, max(0.0, _number(data.get("criticality", 0.0))))
        scale = 1.0 - 0.75 * ratio - 0.2 * criticality
        return min(self.max_interval, max(self.min_interval, self.base_interval * scale))

    def heartbeat_ack(self, node: Any, parent: Any, timestamp: Optional[float] = None) -> None:
        key = (node, parent)
        self._misses[key] = 0
        self._failed_edges.discard(frozenset((node, parent)))
        self._last_ack[key] = time.monotonic() if timestamp is None else _number(timestamp, time.monotonic())
        self._sleeping.discard(node)

    def record_heartbeat(
        self, node: Any, parent: Any, acknowledged: bool = True,
        timestamp: Optional[float] = None,
    ) -> bool:
        if acknowledged:
            self.heartbeat_ack(node, parent, timestamp)
            return False
        key = (node, parent)
        self._misses[key] += 1
        if self._misses[key] >= self.missed_limit:
            self._failed_edges.add(frozenset((node, parent)))
            self._control_events += 1
            self.repair(node, failed_parent=parent)
            return True
        return False

    def check_heartbeats(self, now: Optional[float] = None) -> List[Any]:
        current = time.monotonic() if now is None else _number(now, time.monotonic())
        failed = []
        for child, parent in list(self.primary_parent.items()):
            if not self._up(parent):
                self.handle_failure(node=parent)
                failed.append(child)
                continue
            interval = self.heartbeat_interval(child)
            last = self._last_ack.get((child, parent), current)
            missed = int(max(0.0, current - last) // interval)
            if missed >= self.missed_limit:
                self._failed_edges.add(frozenset((child, parent)))
                self._misses[(child, parent)] = missed
                self._control_events += 1
                self.repair(child, failed_parent=parent)
                failed.append(child)
        return failed

    def _same_boundary(self, source: Any, candidate: Any) -> bool:
        a, b = self.nodes.get(source, {}), self.nodes.get(candidate, {})
        for key in ("zone_id", "network_id"):
            if key in a and key in b and a[key] != b[key]:
                return False
        return True

    def _path(self, source: Any, destination: Any, max_hops: Optional[int] = None) -> Optional[List[Any]]:
        if source not in self.nodes or destination not in self.nodes or not self._up(source) or not self._up(destination):
            return None
        adjacency = self._adjacency()
        queue = deque([(source, [source])])
        seen = {source}
        while queue:
            node, path = queue.popleft()
            if node == destination:
                return path
            if max_hops is not None and len(path) - 1 >= max_hops:
                continue
            for neighbor in adjacency.get(node, ()):
                if neighbor not in seen and self._same_boundary(source, neighbor):
                    seen.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return None

    def repair(self, node: Any, failed_parent: Any = None) -> Optional[List[Any]]:
        if node not in self.nodes or not self.gateways or not self._up(node):
            return None
        gateway_paths = []
        backup = self.backup_parent.get(node)
        backup_link_live = backup in self._adjacency().get(node, ()) if backup is not None else False
        if (
            backup is not None and backup != failed_parent and backup_link_live
            and self._up(backup) and self._same_boundary(node, backup)
        ):
            for gateway in self.gateways:
                tail = self._path(backup, gateway)
                if tail:
                    gateway_paths.append([node] + tail)
        if not gateway_paths:
            # First attempt only the immediate neighborhood.
            for gateway in self.gateways:
                path = self._path(node, gateway, max_hops=1)
                if path:
                    gateway_paths.append(path)
        if not gateway_paths:
            # Expand the search radius incrementally and stop at the configured bound.
            for depth in range(2, self.max_search_hops + 1):
                for gateway in self.gateways:
                    path = self._path(node, gateway, max_hops=depth)
                    if path:
                        gateway_paths.append(path)
                if gateway_paths:
                    break
        route = min(gateway_paths, key=lambda path: (len(path), tuple(map(str, path)))) if gateway_paths else None
        previous = self._routes.get(node)
        if route:
            self._routes[node] = route
            self.primary_parent[node] = route[1] if len(route) > 1 else None
            self._last_ack[(node, self.primary_parent[node])] = time.monotonic()
            self._sleeping.discard(node)
            if previous != route:
                self._reroutes += 1
                self._control_events += 1
            return list(route)
        critical = _number(self.nodes[node].get("criticality", 0.0)) >= 0.5
        if not critical:
            self._sleeping.add(node)
        self._routes.pop(node, None)
        self.primary_parent.pop(node, None)
        return None

    def route(self, source: Any, destination: Any = None, packet: Any = None) -> Optional[List[Any]]:
        if destination is None:
            paths = [self._path(source, gateway, self.max_search_hops) for gateway in self.gateways]
            paths = [path for path in paths if path]
            if not paths:
                return self.repair(source)
            path = min(paths, key=lambda row: (len(row), tuple(map(str, row))))
        else:
            path = self._path(source, destination)
        if path:
            self._routes[source] = path
            if len(path) > 1:
                parent = path[1]
                self.primary_parent[source] = parent
                self._last_ack.setdefault((source, parent), time.monotonic())
            return list(path)
        return None

    def get_next_hop(self, source: Any, destination: Any = None, packet: Any = None) -> Any:
        path = self.route(source, destination, packet)
        return path[1] if path and len(path) > 1 else None

    def handle_failure(self, node: Any = None, link: Any = None) -> Dict[Any, Optional[List[Any]]]:
        if node is not None:
            self._failed_nodes.add(node)
        if link is not None:
            try:
                self._failed_edges.add(frozenset(link))
            except TypeError:
                pass
        affected = {}
        for child, parent in list(self.primary_parent.items()):
            link_failed = False
            if link is not None:
                try:
                    link_failed = frozenset((child, parent)) == frozenset(link)
                except TypeError:
                    link_failed = False
            if (node is not None and parent == node) or link_failed:
                affected[child] = self.repair(child, failed_parent=parent)
        return affected

    def restore(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.discard(node)
        if link is not None:
            try:
                self._failed_edges.discard(frozenset(link))
            except TypeError:
                pass
        self._sleeping.clear()

    @property
    def sleeping_nodes(self) -> Set[Any]:
        return set(self._sleeping)

    def record_packet_result(
        self, delivered: bool, *, critical: bool = False, latency: float = 0.0,
        hops: float = 0.0, battery_consumed: float = 0.0, control_events: int = 0,
    ) -> None:
        self._packets_sent += 1
        self._packets_delivered += int(bool(delivered))
        self._critical_sent += int(bool(critical))
        self._critical_delivered += int(bool(critical and delivered))
        if delivered:
            self._latencies.append(max(0.0, _number(latency)))
            self._hops.append(max(0.0, _number(hops)))
        self._battery_consumed += max(0.0, _number(battery_consumed))
        self._control_events += max(0, int(_number(control_events)))

    def get_metrics(self) -> Dict[str, float]:
        sent, critical = self._packets_sent, self._critical_sent
        return {
            "packets_sent": sent,
            "packets_delivered": self._packets_delivered,
            "packet_delivery_ratio": self._packets_delivered / sent if sent else 0.0,
            "critical_alert_survival_rate": self._critical_delivered / critical if critical else 0.0,
            "average_latency": sum(self._latencies) / len(self._latencies) if self._latencies else 0.0,
            "average_hops": sum(self._hops) / len(self._hops) if self._hops else 0.0,
            "reroute_control_overhead": self._control_events / sent if sent else 0.0,
            "control_events": self._control_events,
            "reroutes": self._reroutes,
            "battery_consumed": self._battery_consumed,
        }


Algorithm = AdaptiveHeartbeatLocalRepair
HLR = AdaptiveHeartbeatLocalRepair
