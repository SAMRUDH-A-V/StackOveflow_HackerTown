"""Criticality-Weighted Backup-Parent Routing (CW-BPR).

Accepts the workspace graph format (``nodes`` mapping and ``edges`` list) or
an object exposing those attributes. Routing methods return node-id paths.
"""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def _parts(graph: Any, nodes: Any, edges: Any) -> Tuple[Dict[Any, dict], List[dict]]:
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
            normalized_nodes = {
                row[0]: dict(row[1]) for row in source_nodes(data=True)
            }
        except (TypeError, AttributeError, ValueError):
            normalized_nodes = {}

    normalized_edges = []
    if source_edges is not None:
        try:
            rows = source_edges(data=True) if callable(source_edges) else source_edges
            for row in rows:
                if isinstance(row, Mapping):
                    u, v = row.get("u"), row.get("v")
                    data = row.get("params", row.get("data", {}))
                    normalized_edges.append(
                        {"u": u, "v": v, "params": data if isinstance(data, dict) else {}}
                    )
                elif len(row) >= 2:
                    data = row[2] if len(row) > 2 and isinstance(row[2], dict) else {}
                    normalized_edges.append({"u": row[0], "v": row[1], "params": data})
        except (TypeError, AttributeError):
            pass
    return normalized_nodes, normalized_edges


class CriticalityWeightedBackupParentRouting:
    """Select scored primary/backup parents and route around failed elements."""

    retention_margin = 0.92

    def __init__(
        self,
        graph: Any = None,
        gateways: Optional[Iterable[Any]] = None,
        *,
        nodes: Any = None,
        edges: Any = None,
        max_children: Optional[int] = None,
        **options: Any,
    ) -> None:
        self.nodes, self.edges = _parts(graph, nodes, edges)
        self.gateways = set(gateways or ())
        if not self.gateways:
            self.gateways = {
                node_id
                for node_id, data in self.nodes.items()
                if data.get("is_gateway") or str(data.get("role", "")).lower() == "gateway"
            }
        self.max_children = max_children
        self.options = options
        self.primary_parent: Dict[Any, Any] = {}
        self.backup_parent: Dict[Any, Any] = {}
        self._failed_nodes: Set[Any] = set()
        self._failed_edges: Set[frozenset] = set()
        self._distances: Dict[Any, float] = {}
        self._previous_routes: Dict[Any, List[Any]] = {}
        self._packets_sent = self._packets_delivered = 0
        self._critical_sent = self._critical_delivered = 0
        self._latencies: List[float] = []
        self._hops: List[float] = []
        self._control_events = 0
        self._battery_consumed = 0.0
        self._rebuild_parents()

    @staticmethod
    def _edge_data(edge: dict) -> dict:
        data = edge.get("params", edge.get("data", {}))
        return data if isinstance(data, dict) else {}

    def _edge_cost(self, edge: dict) -> float:
        data = self._edge_data(edge)
        cost = _number(data.get("distance", data.get("weight", data.get("cost", 1.0))), 1.0)
        return max(cost, 0.000001)

    def _node_up(self, node_id: Any) -> bool:
        data = self.nodes.get(node_id, {})
        return (
            node_id not in self._failed_nodes
            and data.get("alive", data.get("active", True)) is not False
            and str(data.get("status", "up")).lower() not in ("down", "failed", "dead")
            and _number(data.get("battery", data.get("energy", 1.0)), 1.0) > 0
        )

    def _edge_up(self, edge: dict) -> bool:
        data = self._edge_data(edge)
        return (
            frozenset((edge.get("u"), edge.get("v"))) not in self._failed_edges
            and data.get("active", data.get("up", True)) is not False
            and str(data.get("status", "up")).lower() not in ("down", "failed")
        )

    def _adjacency(self, excluded: Optional[Set[Any]] = None) -> Dict[Any, list]:
        excluded = excluded or set()
        adjacency = defaultdict(list)
        for edge in self.edges:
            u, v = edge.get("u"), edge.get("v")
            if u not in self.nodes or v not in self.nodes or u in excluded or v in excluded:
                continue
            if self._node_up(u) and self._node_up(v) and self._edge_up(edge):
                cost = self._edge_cost(edge)
                adjacency[u].append((v, cost))
                adjacency[v].append((u, cost))
        return adjacency

    def _gateway_distances(self, excluded: Optional[Set[Any]] = None) -> Dict[Any, float]:
        adjacency = self._adjacency(excluded)
        distances = {node: 0.0 for node in self.gateways if node in self.nodes and self._node_up(node)}
        queue = [(0.0, str(node), node) for node in distances]
        heapq.heapify(queue)
        while queue:
            distance, _, node = heapq.heappop(queue)
            if distance != distances.get(node):
                continue
            for neighbor, cost in adjacency.get(node, ()):
                new_distance = distance + cost
                if new_distance < distances.get(neighbor, math.inf):
                    distances[neighbor] = new_distance
                    heapq.heappush(queue, (new_distance, str(neighbor), neighbor))
        return distances

    def _criticality(self, node_id: Any) -> float:
        data = self.nodes.get(node_id, {})
        own = _number(data.get("criticality", data.get("priority", 0.0)))
        zone = data.get("zone_id", data.get("zone"))
        zone_value = _number(data.get("zone_criticality", 0.0))
        zone_values = self.options.get("zone_criticality", {})
        if isinstance(zone_values, Mapping):
            zone_value = max(zone_value, _number(zone_values.get(zone, 0.0)))
        return max(0.0, min(1.0, max(own, zone_value)))

    def _candidate_score(self, source: Any, candidate: Any, candidates: list) -> float:
        distances = [self._distances.get(item, math.inf) for item in candidates]
        finite_distances = [value for value in distances if math.isfinite(value)]
        if not finite_distances:
            return 0.0
        farthest = max(finite_distances) or 1.0
        distance_score = 1.0 - min(self._distances.get(candidate, farthest), farthest) / farthest

        batteries = [
            max(0.0, _number(self.nodes.get(item, {}).get("battery",
                      self.nodes.get(item, {}).get("energy", 1.0)), 1.0))
            for item in candidates
        ]
        max_battery = max(batteries) if batteries else 0.0
        battery = max(0.0, _number(self.nodes.get(candidate, {}).get(
            "battery", self.nodes.get(candidate, {}).get("energy", 1.0)), 1.0))
        battery_score = battery / max_battery if max_battery > 0 else 0.0

        queue_sizes = [
            max(0.0, _number(self.nodes.get(item, {}).get("queue_size",
                      self.nodes.get(item, {}).get("queue", 0.0))))
            for item in candidates
        ]
        max_queue = max(queue_sizes) if queue_sizes else 0.0
        queue_size = max(0.0, _number(self.nodes.get(candidate, {}).get(
            "queue_size", self.nodes.get(candidate, {}).get("queue", 0.0))))
        queue_score = 1.0 - queue_size / max_queue if max_queue > 0 else 1.0

        weights = [0.45, 0.25, 0.15, 0.15]
        if battery < 0.25 * max_battery:
            weights[1] += 0.12
            weights[0] -= 0.06
            weights[2] -= 0.06
        if max_queue and queue_size > 0.7 * max_queue:
            weights[2] += 0.12
            weights[0] -= 0.06
            weights[1] -= 0.06
        source_criticality = self._criticality(source)
        if source_criticality > 0.6:
            weights[3] += 0.1
            weights[0] -= 0.05
            weights[2] -= 0.05
        total = sum(max(0.01, value) for value in weights)
        weights = [max(0.01, value) / total for value in weights]
        return (
            weights[0] * distance_score
            + weights[1] * battery_score
            + weights[2] * queue_score
            + weights[3] * self._criticality(candidate)
        )

    def _child_limit(self, node_id: Any) -> int:
        value = self.nodes.get(node_id, {}).get("max_children", self.max_children)
        if value is None:
            return len(self.nodes)
        return max(0, int(_number(value, 0)))

    def _rebuild_parents(self) -> None:
        self._distances = self._gateway_distances()
        self.primary_parent.clear()
        self.backup_parent.clear()
        primary_children = defaultdict(int)
        backup_children = defaultdict(int)
        for source in sorted(self.nodes, key=lambda node: self._distances.get(node, math.inf), reverse=True):
            if source in self.gateways or source not in self._distances:
                continue
            source_distance = self._distances[source]
            candidates = []
            for neighbor, _ in self._adjacency().get(source, ()):
                if self._distances.get(neighbor, math.inf) < source_distance:
                    candidates.append(neighbor)
            scores = {
                node: self._candidate_score(source, node, candidates)
                for node in candidates
            }
            candidates.sort(key=lambda node: (-scores[node], str(node)))
            available = [node for node in candidates if primary_children[node] < self._child_limit(node)]
            if not available:
                continue
            primary = available[0]
            self.primary_parent[source] = primary
            primary_children[primary] += 1
            backup_distances = self._gateway_distances(excluded={primary, source})
            for backup in available[1:]:
                if backup == primary or backup_children[backup] >= self._child_limit(backup):
                    continue
                if backup in backup_distances:
                    self.backup_parent[source] = backup
                    backup_children[backup] += 1
                    break

    def _path_to_gateway(
        self, source: Any, excluded: Optional[Set[Any]] = None
    ) -> Optional[List[Any]]:
        excluded = set(excluded or ())
        if source in excluded or not self._node_up(source):
            return None
        if source in self.gateways:
            return [source]
        path, seen = [source], {source}
        current = source
        for _ in range(len(self.nodes)):
            primary = self.primary_parent.get(current)
            backup = self.backup_parent.get(current)
            options = [primary, backup]
            next_hop = next(
                (
                    item for item in options
                    if item is not None and item not in excluded and item not in seen
                    and self._node_up(item)
                    and self._has_live_link(current, item)
                ),
                None,
            )
            if next_hop is None:
                alternatives = [
                    item for item, distance in self._distances.items()
                    if item not in excluded and item not in seen and distance < self._distances.get(current, math.inf)
                    and self._node_up(item) and self._has_live_link(current, item)
                ]
                next_hop = min(alternatives, key=lambda item: self._distances[item]) if alternatives else None
            if next_hop is None:
                return None
            path.append(next_hop)
            if next_hop in self.gateways:
                return path
            seen.add(next_hop)
            current = next_hop
        return None

    def _has_live_link(self, u: Any, v: Any) -> bool:
        return any(
            {edge.get("u"), edge.get("v")} == {u, v} and self._edge_up(edge)
            for edge in self.edges
        )

    def _shortest_path(self, source: Any, destination: Any) -> Optional[List[Any]]:
        if source not in self.nodes or destination not in self.nodes:
            return None
        if not self._node_up(source) or not self._node_up(destination):
            return None
        adjacency = self._adjacency()
        costs, previous = {source: 0.0}, {}
        queue = [(0.0, str(source), source)]
        while queue:
            cost, _, node = heapq.heappop(queue)
            if cost != costs.get(node):
                continue
            if node == destination:
                path = [node]
                while node in previous:
                    node = previous[node]
                    path.append(node)
                path.reverse()
                return path
            for neighbor, weight in adjacency.get(node, ()):
                next_cost = cost + weight
                if next_cost < costs.get(neighbor, math.inf):
                    costs[neighbor] = next_cost
                    previous[neighbor] = node
                    heapq.heappush(queue, (next_cost, str(neighbor), neighbor))
        return None

    def route(self, source: Any, destination: Any = None, packet: Any = None) -> Optional[List[Any]]:
        if destination is None:
            if not self.gateways:
                return None
            candidates = []
            for gateway in self.gateways:
                path = self._path_to_gateway(source)
                if path and path[-1] == gateway:
                    candidates.append(path)
            new_path = min(candidates, key=len) if candidates else self._path_to_gateway(source)
        else:
            new_path = self._shortest_path(source, destination)
        if not new_path:
            return None
        old_path = self._previous_routes.get(source)
        if old_path and self._path_is_live(old_path) and destination is None:
            old_cost = self._path_cost(old_path)
            new_cost = self._path_cost(new_path)
            if old_cost > 0 and new_cost >= self.retention_margin * old_cost:
                new_path = old_path
        if old_path is not None and old_path != new_path:
            self._control_events += 1
        self._previous_routes[source] = list(new_path)
        return list(new_path)

    def get_next_hop(self, source: Any, destination: Any = None, packet: Any = None) -> Any:
        path = self.route(source, destination, packet)
        return path[1] if path and len(path) > 1 else None

    def _path_is_live(self, path: List[Any]) -> bool:
        return all(self._node_up(node) for node in path) and all(
            self._has_live_link(path[index], path[index + 1])
            for index in range(len(path) - 1)
        )

    def _path_cost(self, path: List[Any]) -> float:
        result = 0.0
        for index in range(len(path) - 1):
            match = next(
                (edge for edge in self.edges
                 if {edge.get("u"), edge.get("v")} == {path[index], path[index + 1]}
                 and self._edge_up(edge)),
                None,
            )
            if match is None:
                return math.inf
            result += self._edge_cost(match)
        return result

    def handle_failure(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.add(node)
        if link is not None:
            try:
                u, v = link
                self._failed_edges.add(frozenset((u, v)))
            except (TypeError, ValueError):
                pass
        self._rebuild_parents()

    def restore(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.discard(node)
        if link is not None:
            try:
                u, v = link
                self._failed_edges.discard(frozenset((u, v)))
            except (TypeError, ValueError):
                pass
        self._rebuild_parents()

    def record_packet_result(
        self,
        delivered: bool,
        *,
        critical: bool = False,
        latency: float = 0.0,
        hops: float = 0.0,
        battery_consumed: float = 0.0,
        control_events: int = 0,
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
        sent = self._packets_sent
        critical = self._critical_sent
        return {
            "packets_sent": sent,
            "packets_delivered": self._packets_delivered,
            "packet_delivery_ratio": self._packets_delivered / sent if sent else 0.0,
            "critical_alert_survival_rate": self._critical_delivered / critical if critical else 0.0,
            "average_latency": sum(self._latencies) / len(self._latencies) if self._latencies else 0.0,
            "average_hops": sum(self._hops) / len(self._hops) if self._hops else 0.0,
            "reroute_control_overhead": self._control_events / sent if sent else 0.0,
            "control_events": self._control_events,
            "battery_consumed": self._battery_consumed,
        }


Algorithm = CriticalityWeightedBackupParentRouting
CW_BPR = CriticalityWeightedBackupParentRouting
