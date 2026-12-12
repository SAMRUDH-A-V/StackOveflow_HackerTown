"""Priority-Aware Graceful Degradation (PAGD)."""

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


class PriorityAwareGracefulDegradation:
    """Prioritize alarm delivery and shed less important work under pressure."""

    CRITICAL = "Critical"
    STANDARD = "Standard"
    BULK = "Bulk"

    def __init__(
        self,
        graph: Any = None,
        gateways: Optional[Iterable[Any]] = None,
        *,
        nodes: Any = None,
        edges: Any = None,
        queue_capacity: int = 32,
        critical_reserve_fraction: float = 0.2,
        **options: Any,
    ) -> None:
        self.nodes, self.edges = _graph_parts(graph, nodes, edges)
        self.gateways = set(gateways or ())
        if not self.gateways:
            self.gateways = {
                key for key, data in self.nodes.items()
                if data.get("is_gateway") or str(data.get("role", "")).lower() == "gateway"
            }
        self.default_capacity = max(1, int(queue_capacity))
        self.critical_reserve_fraction = min(0.8, max(0.0, _number(critical_reserve_fraction, 0.2)))
        self.options = options
        self._queues: Dict[Any, list] = defaultdict(list)
        self._sequence = 0
        self._failed_nodes: Set[Any] = set()
        self._failed_edges: Set[frozenset] = set()
        self._congestion = 0.0
        self._standard_admission_counter = 0
        self._dropped = {self.CRITICAL: 0, self.STANDARD: 0, self.BULK: 0}
        self._packets_sent = self._packets_delivered = 0
        self._critical_sent = self._critical_delivered = 0
        self._latencies: List[float] = []
        self._hops: List[float] = []
        self._battery_consumed = 0.0
        self._control_events = self._reroutes = 0
        self._previous_routes: Dict[Any, List[Any]] = {}

    @classmethod
    def classify(cls, packet: Any) -> str:
        if isinstance(packet, Mapping):
            explicit = str(
                packet.get("traffic_class")
                or packet.get("qos")
                or packet.get("priority", "")
            ).strip().lower()
            kind = str(packet.get("type", packet.get("kind", ""))).strip().lower()
            if packet.get("critical") or packet.get("emergency") or packet.get("alarm"):
                return cls.CRITICAL
            if explicit in ("critical", "premium", "alarm", "emergency"):
                return cls.CRITICAL
            if explicit in ("bulk", "diagnostic", "background"):
                return cls.BULK
            if any(word in kind for word in ("alarm", "emergency", "critical")):
                return cls.CRITICAL
            if any(word in kind for word in ("diagnostic", "bulk", "debug")):
                return cls.BULK
        return cls.STANDARD

    def _capacity(self, node: Any) -> int:
        value = self.nodes.get(node, {}).get("queue_capacity", self.default_capacity)
        return max(1, int(_number(value, self.default_capacity)))

    def _load(self, node: Any) -> float:
        data = self.nodes.get(node, {})
        capacity = self._capacity(node)
        reported_queue = max(0.0, _number(data.get("queue_size", data.get("queue", 0.0))))
        reported_load = min(1.0, max(0.0, _number(data.get("load", 0.0))))
        internal_load = len(self._queues.get(node, ())) / capacity
        return min(1.0, max(internal_load, reported_queue / capacity, reported_load))

    def _refresh_congestion(self, observed: Optional[float] = None) -> None:
        queue_pressure = max(
            (self._load(node) for node in self._queues),
            default=0.0,
        )
        supplied = min(1.0, max(0.0, _number(observed))) if observed is not None else 0.0
        self._congestion = max(queue_pressure, supplied)

    def _failure_pressure(self) -> float:
        count = len(self._failed_nodes) + len(self._failed_edges)
        return min(1.0, count / max(1, len(self.nodes) // 3 or 1))

    def _degradation_level(self, node: Any, congestion: Optional[float] = None) -> int:
        pressure = max(
            self._load(node),
            min(1.0, max(0.0, _number(congestion, self._congestion))),
            self._failure_pressure(),
        )
        return 0 if pressure < 0.5 else (1 if pressure < 0.8 else 2)

    def enqueue_packet(
        self, packet: Any, node: Any = None, *, congestion: Optional[float] = None
    ) -> bool:
        node_id = node if node is not None else packet.get("node_id") if isinstance(packet, Mapping) else None
        traffic_class = self.classify(packet)
        capacity = self._capacity(node_id)
        queue = self._queues[node_id]
        self._refresh_congestion(congestion)
        level = self._degradation_level(node_id, congestion)
        reserve = min(capacity - 1, int(math.ceil(capacity * self.critical_reserve_fraction)))
        standard_limit = capacity - reserve if level else capacity
        bulk_limit = max(1, int(capacity * (0.6 if level < 2 else 0.35)))

        if traffic_class == self.BULK and (level >= 1 or len(queue) >= bulk_limit):
            self._dropped[self.BULK] += 1
            return False
        if traffic_class == self.STANDARD:
            self._standard_admission_counter += 1
            if level >= 2 and self._standard_admission_counter % 2:
                self._dropped[self.STANDARD] += 1
                return False
            if len(queue) >= standard_limit:
                self._dropped[self.STANDARD] += 1
                return False
        if len(queue) >= capacity:
            if traffic_class != self.CRITICAL or not self._evict_lower_priority(queue):
                self._dropped[traffic_class] += 1
                return False

        self._sequence += 1
        priority = {self.CRITICAL: 0, self.STANDARD: 1, self.BULK: 2}[traffic_class]
        heapq.heappush(queue, (priority, self._sequence, traffic_class, packet))
        self._refresh_congestion(congestion)
        return True

    def _evict_lower_priority(self, queue: list) -> bool:
        candidates = [
            (entry[0], entry[1], index)
            for index, entry in enumerate(queue)
            if entry[2] != self.CRITICAL
        ]
        if not candidates:
            return False
        _, _, index = max(candidates)
        removed = queue[index]
        queue[index] = queue[-1]
        queue.pop()
        if index < len(queue):
            heapq.heapify(queue)
        self._dropped[removed[2]] += 1
        return True

    def dequeue_packet(self, node: Any = None) -> Any:
        queue = self._queues.get(node)
        if not queue:
            return None
        packet = heapq.heappop(queue)[3]
        self._refresh_congestion()
        return packet

    def queue_size(self, node: Any = None) -> int:
        if node is not None:
            return len(self._queues.get(node, ()))
        return sum(len(queue) for queue in self._queues.values())

    def retry_limit(self, packet: Any) -> int:
        traffic_class = self.classify(packet)
        return 3 if traffic_class == self.CRITICAL else (1 if traffic_class == self.STANDARD else 0)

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
            capacity = _number(data.get("bandwidth", data.get("capacity", math.inf)), math.inf)
            used = _number(data.get("used_bandwidth", data.get("utilization", 0.0)))
            if capacity > 0 and used >= capacity:
                continue
            result[u].append((v, data))
            result[v].append((u, data))
        return result

    def _path_cost(self, edge_data: dict, traffic_class: str, next_node: Any) -> float:
        latency = max(0.001, _number(edge_data.get("latency", edge_data.get("weight", 1.0)), 1.0))
        utilization = min(1.0, max(0.0, _number(edge_data.get("utilization", 0.0))))
        queue_pressure = self._load(next_node)
        energy = max(0.0, _number(
            self.nodes.get(next_node, {}).get("battery",
            self.nodes.get(next_node, {}).get("energy", 1.0)), 1.0))
        energy_cost = 1.0 / max(0.05, energy)
        if traffic_class == self.CRITICAL:
            return latency * (1.0 + utilization + queue_pressure) + energy_cost * 0.05
        if traffic_class == self.BULK:
            return latency * 0.5 + energy_cost + utilization * 2.0
        return latency * (1.0 + utilization) + queue_pressure + energy_cost * 0.25

    def route(self, source: Any, destination: Any = None, packet: Any = None) -> Optional[List[Any]]:
        traffic_class = self.classify(packet or {})
        targets = {destination} if destination is not None else self.gateways
        if source not in self.nodes or not self._up(source) or not targets:
            return None
        adjacency = self._adjacency()
        costs, previous = {source: 0.0}, {}
        queue = [(0.0, str(source), source)]
        target = None
        while queue:
            cost, _, node = heapq.heappop(queue)
            if cost != costs.get(node):
                continue
            if node in targets:
                target = node
                break
            for neighbor, data in adjacency.get(node, ()):
                next_cost = cost + self._path_cost(data, traffic_class, neighbor)
                if next_cost < costs.get(neighbor, math.inf):
                    costs[neighbor] = next_cost
                    previous[neighbor] = node
                    heapq.heappush(queue, (next_cost, str(neighbor), neighbor))
        if target is None:
            return None
        path = [target]
        while path[-1] != source:
            parent = previous.get(path[-1])
            if parent is None:
                return None
            path.append(parent)
        path.reverse()
        old = self._previous_routes.get(source)
        if old and self._path_is_live(old) and destination is None:
            old_cost = self._route_cost(old, traffic_class)
            new_cost = self._route_cost(path, traffic_class)
            if old_cost > 0 and new_cost >= 0.92 * old_cost:
                path = old
        if old is not None and old != path:
            self._reroutes += 1
            self._control_events += 1
        self._previous_routes[source] = list(path)
        return list(path)

    def _route_cost(self, path: List[Any], traffic_class: str) -> float:
        adjacency = self._adjacency()
        total = 0.0
        for index in range(len(path) - 1):
            data = next(
                (attrs for neighbor, attrs in adjacency.get(path[index], ()) if neighbor == path[index + 1]),
                None,
            )
            if data is None:
                return math.inf
            total += self._path_cost(data, traffic_class, path[index + 1])
        return total

    def _path_is_live(self, path: List[Any]) -> bool:
        adjacency = self._adjacency()
        return all(self._up(node) for node in path) and all(
            any(neighbor == path[index + 1] for neighbor, _ in adjacency.get(path[index], ()))
            for index in range(len(path) - 1)
        )

    def get_next_hop(self, source: Any, destination: Any = None, packet: Any = None) -> Any:
        path = self.route(source, destination, packet)
        return path[1] if path and len(path) > 1 else None

    def handle_failure(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.add(node)
        if link is not None:
            try:
                self._failed_edges.add(frozenset(link))
            except TypeError:
                pass

    def restore(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.discard(node)
        if link is not None:
            try:
                self._failed_edges.discard(frozenset(link))
            except TypeError:
                pass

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

    def get_metrics(self) -> Dict[str, Any]:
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
            "dropped_critical": self._dropped[self.CRITICAL],
            "dropped_standard": self._dropped[self.STANDARD],
            "dropped_bulk": self._dropped[self.BULK],
        }


Algorithm = PriorityAwareGracefulDegradation
PAGD = PriorityAwareGracefulDegradation
