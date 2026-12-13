"""Adaptive Criticality-Aware Mesh Routing & Healing (ACMRH).

The class composes the workspace's CW-BPR, HLR, and PAGD strategies behind
the same routing and metrics interface used by the visual runner.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from algo1 import Algorithm as ParentRouting
from algo2 import Algorithm as LocalRepair
from algo3 import Algorithm as PriorityRouting


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


class AdaptiveCriticalityAwareMeshRouting:
    """Combine scored backup routing, heartbeat repair, and QoS triage."""

    retention_margin = 0.92

    def __init__(
        self,
        graph: Any = None,
        gateways: Optional[Iterable[Any]] = None,
        *,
        nodes: Any = None,
        edges: Any = None,
        max_children: Optional[int] = None,
        missed_heartbeats: int = 3,
        heartbeat_interval: float = 0.5,
        min_heartbeat_interval: float = 0.25,
        max_heartbeat_interval: float = 3.0,
        max_search_hops: int = 5,
        queue_capacity: int = 32,
        critical_reserve_fraction: float = 0.2,
        **options: Any,
    ) -> None:
        self._parents = ParentRouting(
            graph,
            gateways,
            nodes=nodes,
            edges=edges,
            max_children=max_children,
            **options,
        )
        self.nodes = self._parents.nodes
        self.edges = self._parents.edges
        self.gateways = set(self._parents.gateways)
        self._repair = LocalRepair(
            nodes=self.nodes,
            edges=self.edges,
            gateways=self.gateways,
            parent=self._parents.primary_parent,
            backup_parent=self._parents.backup_parent,
            missed_heartbeats=missed_heartbeats,
            heartbeat_interval=heartbeat_interval,
            min_heartbeat_interval=min_heartbeat_interval,
            max_heartbeat_interval=max_heartbeat_interval,
            max_search_hops=max_search_hops,
        )
        self._priority = PriorityRouting(
            nodes=self.nodes,
            edges=self.edges,
            gateways=self.gateways,
            queue_capacity=queue_capacity,
            critical_reserve_fraction=critical_reserve_fraction,
        )
        self._previous_routes: Dict[Tuple[Any, Any], List[Any]] = {}
        self._failed_nodes: Set[Any] = set()
        self._failed_links: Set[frozenset] = set()
        self._backoff_until: Dict[Any, float] = {}
        self._packets_sent = 0
        self._packets_delivered = 0
        self._critical_sent = 0
        self._critical_delivered = 0
        self._latencies: List[float] = []
        self._hops: List[float] = []
        self._battery_consumed = 0.0
        self._control_events = 0
        self._reroutes = 0
        self._local_repairs = 0
        self._heartbeat_misses = 0
        self._options = options

    @property
    def primary_parent(self) -> Dict[Any, Any]:
        return self._parents.primary_parent

    @property
    def backup_parent(self) -> Dict[Any, Any]:
        return self._parents.backup_parent

    @property
    def sleeping_nodes(self) -> Set[Any]:
        return self._repair.sleeping_nodes

    @staticmethod
    def classify(packet: Any) -> str:
        return PriorityRouting.classify(packet)

    def enqueue_packet(
        self, packet: Any, node: Any = None, *, congestion: Optional[float] = None
    ) -> bool:
        return self._priority.enqueue_packet(packet, node=node, congestion=congestion)

    def dequeue_packet(self, node: Any = None) -> Any:
        return self._priority.dequeue_packet(node)

    def queue_size(self, node: Any = None) -> int:
        return self._priority.queue_size(node)

    def retry_limit(self, packet: Any) -> int:
        return self._priority.retry_limit(packet)

    def heartbeat_interval(self, node: Any) -> float:
        return self._repair.heartbeat_interval(node)

    def heartbeat_ack(
        self, node: Any, parent: Any, timestamp: Optional[float] = None
    ) -> None:
        link = frozenset((node, parent))
        was_failed = link in self._failed_links
        self._repair.heartbeat_ack(node, parent, timestamp)
        if was_failed:
            self.restore(link=(node, parent))
        self._backoff_until.pop(node, None)

    def record_heartbeat(
        self,
        node: Any,
        parent: Any,
        acknowledged: bool = True,
        timestamp: Optional[float] = None,
    ) -> bool:
        previous_route = self._repair._routes.get(node)
        failed = self._repair.record_heartbeat(
            node, parent, acknowledged=acknowledged, timestamp=timestamp
        )
        if failed:
            link = frozenset((node, parent))
            if link not in self._failed_links:
                self._failed_links.add(link)
                self._parents.handle_failure(link=(node, parent))
                self._priority.handle_failure(link=(node, parent))
                self._heartbeat_misses += 1
                self._control_events += 1
                self._sync_parent_tables()
                self._record_repair_change(node, previous_route)
        return failed

    def check_heartbeats(self, now: Optional[float] = None) -> List[Any]:
        before_nodes = set(self._repair._failed_nodes)
        before_links = set(self._repair._failed_edges)
        before_routes = {
            node: list(path) for node, path in self._repair._routes.items()
        }
        affected = self._repair.check_heartbeats(now)
        new_nodes = self._repair._failed_nodes - before_nodes
        new_links = self._repair._failed_edges - before_links
        for node in new_nodes:
            self._failed_nodes.add(node)
            self._parents.handle_failure(node=node)
            self._priority.handle_failure(node=node)
            self._control_events += 1
        for link in new_links:
            self._failed_links.add(link)
            self._parents.handle_failure(link=tuple(link))
            self._priority.handle_failure(link=tuple(link))
            self._heartbeat_misses += 1
            self._control_events += 1
        if new_nodes or new_links:
            self._sync_parent_tables()
            self._backoff_until.clear()
        for node in affected:
            self._record_repair_change(node, before_routes.get(node))
        return affected

    def _record_repair_change(
        self, node: Any, previous_route: Optional[List[Any]]
    ) -> None:
        current_route = self._repair._routes.get(node)
        if current_route and current_route != previous_route:
            self._reroutes += 1
            self._local_repairs += 1
            self._control_events += 1

    def _sync_parent_tables(self) -> None:
        self._repair.primary_parent.update(self._parents.primary_parent)
        self._repair.backup_parent.update(self._parents.backup_parent)

    def _path_is_live(self, path: List[Any]) -> bool:
        return bool(path) and self._parents._path_is_live(path)

    def _within_boundary(self, path: List[Any]) -> bool:
        return all(
            self._repair._same_boundary(path[0], node)
            for node in path[1:]
        )

    def _edge_data(self, left: Any, right: Any) -> dict:
        for edge in self.edges:
            if {edge.get("u"), edge.get("v")} == {left, right}:
                return self._parents._edge_data(edge)
        return {}

    def _path_features(self, path: List[Any]) -> Dict[str, float]:
        distance = latency = quality_cost = energy_cost = 0.0
        for index in range(len(path) - 1):
            left, right = path[index], path[index + 1]
            data = self._edge_data(left, right)
            edge = next(
                (
                    candidate for candidate in self.edges
                    if {candidate.get("u"), candidate.get("v")} == {left, right}
                ),
                None,
            )
            if edge is not None:
                distance += self._parents._edge_cost(edge)
            latency += max(
                0.001,
                _number(data.get("latency", data.get("weight", 1.0)), 1.0),
            )
            link_quality = data.get("link_quality", data.get("quality"))
            if link_quality is not None:
                quality_cost += 1.0 - min(1.0, max(0.0, _number(link_quality)))
            else:
                quality_cost += max(
                    0.0,
                    _number(data.get("error_rate", data.get("loss_rate", data.get("packet_loss", 0.0)))),
                )
            quality_cost += min(1.0, max(0.0, _number(data.get("utilization", 0.0)))) * 0.25

        queue_load = slot_pressure = criticality = 0.0
        interior = path[1:-1]
        for node in interior:
            data = self.nodes.get(node, {})
            queue_load += self._priority._load(node)
            slots = self._parents._child_limit(node)
            if slots > 0:
                children = sum(
                    1 for parent in self._parents.primary_parent.values()
                    if parent == node
                )
                slot_pressure += min(1.0, children / slots)
            else:
                slot_pressure += 1.0
            battery = max(
                0.05,
                _number(data.get("battery", data.get("energy", 1.0)), 1.0),
            )
            initial = max(
                0.05,
                _number(
                    data.get("initial_battery", data.get("initial_energy", battery)),
                    battery,
                ),
            )
            energy_cost += 1.0 - min(1.0, battery / initial)
            criticality += self._parents._criticality(node)

        divisor = max(1, len(interior))
        return {
            "distance": distance,
            "latency": latency,
            "quality": quality_cost,
            "energy": energy_cost / divisor,
            "load": queue_load / divisor,
            "slots": slot_pressure / divisor,
            "hops": max(0, len(path) - 1),
            "criticality": criticality / divisor,
        }

    @staticmethod
    def _normalized(value: float, values: List[float], higher_is_better: bool = False) -> float:
        low, high = min(values), max(values)
        if high <= low:
            return 0.5
        normalized = (value - low) / (high - low)
        return 1.0 - normalized if higher_is_better else normalized

    def _rank_routes(self, paths: List[List[Any]], traffic_class: str) -> List[Tuple[float, List[Any]]]:
        weights = {
            "Critical": {
                "distance": 0.08, "latency": 0.22, "quality": 0.20,
                "energy": 0.08, "load": 0.10, "slots": 0.08,
                "hops": 0.06, "criticality": 0.18,
            },
            "Standard": {
                "distance": 0.16, "latency": 0.16, "quality": 0.13,
                "energy": 0.14, "load": 0.13, "slots": 0.10,
                "hops": 0.10, "criticality": 0.08,
            },
            "Bulk": {
                "distance": 0.09, "latency": 0.09, "quality": 0.10,
                "energy": 0.24, "load": 0.22, "slots": 0.12,
                "hops": 0.08, "criticality": 0.06,
            },
        }.get(traffic_class, {})
        features = [self._path_features(path) for path in paths]
        metrics = {}
        for name in weights:
            metrics[name] = [row[name] for row in features]
        ranked = []
        for path, row in zip(paths, features):
            score = 0.0
            for name, weight in weights.items():
                score += weight * self._normalized(
                    row[name],
                    metrics[name],
                    higher_is_better=name == "criticality",
                )
            ranked.append((score, path))
        return sorted(ranked, key=lambda item: (item[0], tuple(map(str, item[1]))))

    def _backoff_seconds(self, node: Any) -> float:
        data = self.nodes.get(node, {})
        battery = max(0.0, _number(data.get("battery", data.get("energy", 1.0)), 1.0))
        initial = max(
            0.001,
            _number(data.get("initial_battery", data.get("initial_energy", 1.0)), 1.0),
        )
        ratio = min(1.0, battery / initial)
        criticality = min(1.0, max(0.0, self._parents._criticality(node)))
        return max(1.0, min(60.0, 5.0 + 30.0 * (1.0 - ratio) - 4.0 * criticality))

    def route(
        self, source: Any, destination: Any = None, packet: Any = None
    ) -> Optional[List[Any]]:
        traffic_class = self.classify(packet or {})
        backoff_until = self._backoff_until.get(source, 0.0)
        if (
            source in self.sleeping_nodes
            and time.monotonic() < backoff_until
            and traffic_class != PriorityRouting.CRITICAL
        ):
            return None
        if not self._parents._node_up(source):
            return None

        parent_path = self._parents.route(source, destination, packet)
        self._sync_parent_tables()
        if destination is None:
            repair_path = self._repair.route(source, packet=packet)
        else:
            repair_path = self._repair._path(
                source, destination, max_hops=self._repair.max_search_hops
            )
        priority_path = self._priority.route(source, destination, packet)

        paths = []
        for path in (parent_path, repair_path, priority_path):
            if (
                path
                and self._path_is_live(path)
                and self._within_boundary(path)
                and (destination is None or path[-1] == destination)
                and tuple(path) not in {tuple(item) for item in paths}
            ):
                paths.append(path)

        key = (source, destination)
        previous = self._previous_routes.get(key)
        if not paths:
            self._repair.repair(source, failed_parent=self._repair.primary_parent.get(source))
            if source in self.sleeping_nodes:
                self._backoff_until[source] = time.monotonic() + self._backoff_seconds(source)
            return None

        ranked = self._rank_routes(paths, traffic_class)
        best_score, best_path = ranked[0]
        if previous and self._path_is_live(previous):
            old_entry = next(
                (score for score, path in ranked if path == previous),
                None,
            )
            if old_entry is not None and best_path != previous:
                if old_entry <= 0.0 or best_score >= self.retention_margin * old_entry:
                    best_path = previous
                else:
                    self._reroutes += 1
                    self._local_repairs += 1
                    self._control_events += 1
        elif previous:
            self._reroutes += 1
            self._local_repairs += 1
            self._control_events += 1

        self._previous_routes[key] = list(best_path)
        self._backoff_until.pop(source, None)
        return list(best_path)

    def get_next_hop(
        self, source: Any, destination: Any = None, packet: Any = None
    ) -> Any:
        path = self.route(source, destination, packet)
        return path[1] if path and len(path) > 1 else None

    def handle_failure(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.add(node)
        normalized_link = None
        if link is not None:
            try:
                left, right = link
                normalized_link = frozenset((left, right))
                self._failed_links.add(normalized_link)
            except (TypeError, ValueError):
                normalized_link = None
        self._repair.handle_failure(node=node, link=link)
        self._parents.handle_failure(node=node, link=link)
        self._priority.handle_failure(node=node, link=link)
        self._sync_parent_tables()
        self._backoff_until.clear()
        if node is not None or normalized_link is not None:
            self._control_events += 1

    def restore(self, node: Any = None, link: Any = None) -> None:
        if node is not None:
            self._failed_nodes.discard(node)
            self._backoff_until.pop(node, None)
        if link is not None:
            try:
                self._failed_links.discard(frozenset(link))
            except TypeError:
                pass
        self._repair.restore(node=node, link=link)
        self._parents.restore(node=node, link=link)
        self._priority.restore(node=node, link=link)
        self._sync_parent_tables()
        self._backoff_until.clear()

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

    def get_metrics(self) -> Dict[str, Any]:
        sent = self._packets_sent
        critical = self._critical_sent
        priority_metrics = self._priority.get_metrics()
        return {
            "packets_sent": sent,
            "packets_delivered": self._packets_delivered,
            "packet_delivery_ratio": self._packets_delivered / sent if sent else 0.0,
            "critical_alert_survival_rate": (
                self._critical_delivered / critical if critical else 0.0
            ),
            "average_latency": (
                sum(self._latencies) / len(self._latencies) if self._latencies else 0.0
            ),
            "average_hops": sum(self._hops) / len(self._hops) if self._hops else 0.0,
            "reroute_control_overhead": self._control_events / sent if sent else 0.0,
            "control_events": self._control_events,
            "reroutes": self._reroutes,
            "local_repairs": self._local_repairs,
            "heartbeat_misses": self._heartbeat_misses,
            "sleeping_nodes": len(self.sleeping_nodes),
            "battery_consumed": self._battery_consumed,
            "dropped_critical": priority_metrics.get("dropped_critical", 0),
            "dropped_standard": priority_metrics.get("dropped_standard", 0),
            "dropped_bulk": priority_metrics.get("dropped_bulk", 0),
        }


Algorithm = AdaptiveCriticalityAwareMeshRouting
ACMRH = AdaptiveCriticalityAwareMeshRouting
