"""
custom_algo2.py
DAPR — Dynamic Adaptive Priority-constrained Routing.

Independent multi-objective, priority-constrained, self-healing mesh routing
algorithm compatible with dict-based and object-based graph representations.
"""

from __future__ import annotations

import copy
import heapq
import math
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


class Algorithm:
    """Adaptive self-healing multi-objective routing algorithm (DAPR)."""

    NAME = "DAPR"
    FULL_NAME = "Dynamic Adaptive Priority-constrained Routing"

    def __init__(
        self,
        graph: Optional[Any] = None,
        nodes: Optional[Any] = None,
        edges: Optional[Any] = None,
        gateways: Optional[Any] = None,
        *,
        alpha: float = 0.50,
        beta: float = 0.30,
        gamma: float = 0.20,
        hysteresis: float = 0.12,
        default_priority: float = 0.0,
        default_latency: float = 10.0,
        default_distance: float = 10.0,
        default_utilization: float = 0.2,
        max_radio_range: Optional[float] = None,
        candidate_links: Optional[List[Dict[str, Any]]] = None,
        auto_recover: bool = True,
    ) -> None:
        # Adaptive normalized weights: alpha (latency), beta (distance), gamma (congestion)
        self.alpha, self.beta, self.gamma = self._normalize_weights(alpha, beta, gamma)
        self.base_weights = (self.alpha, self.beta, self.gamma)
        self.hysteresis = max(0.0, min(0.95, float(hysteresis)))

        # Safe defaults when attributes are omitted by graph schema
        self.default_priority = float(default_priority)
        self.default_latency = max(0.01, float(default_latency))
        self.default_distance = max(0.01, float(default_distance))
        self.default_utilization = max(0.0, min(1.0, float(default_utilization)))
        self.max_radio_range = float(max_radio_range) if max_radio_range is not None else None
        self.auto_recover = bool(auto_recover)

        # Separate physical topology from active routing state
        self.physical_nodes: Dict[str, Dict[str, Any]] = {}
        self.physical_edges: List[Dict[str, Any]] = []
        self.active_edges: List[Dict[str, Any]] = []

        self.failed_nodes: Set[str] = set()
        self.failed_links: Set[Tuple[str, str]] = set()
        self.recovering_links: Set[Tuple[str, str]] = set()

        # Optional explicitly supplied candidate links for Stage B/C topology reconstruction
        self.candidate_links: List[Dict[str, Any]] = []
        if candidate_links:
            for item in candidate_links:
                self.register_candidate_link(item)

        # Gateways / fallback destinations
        self.gateways: List[str] = []
        if gateways is not None:
            if isinstance(gateways, (list, tuple, set)):
                self.gateways = [str(g) for g in gateways]
            else:
                self.gateways = [str(gateways)]

        # Route cache per (source, destination) -> {"path": [...], "cost": float}
        self._last_routes: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._last_recovery_status: Optional[str] = None

        # Metrics tracking
        self._latencies_recorded: List[float] = []
        self._hops_recorded: List[int] = []
        self.metrics: Dict[str, Any] = {
            "total_routing_requests": 0,
            "successful_routes": 0,
            "failed_routes": 0,
            "reroutes": 0,
            "link_failures_detected": 0,
            "node_failures_detected": 0,
            "new_connections_established": 0,
            "failed_connection_attempts": 0,
            "recovery_attempts": 0,
            "successful_topology_recoveries": 0,
            "average_route_latency": 0.0,
            "average_hop_count": 0.0,
            "priority_violations": 0,
            "packets_delivered": 0,
            "packets_dropped": 0,
            "critical_packets": 0,
            "battery_consumed": 0.0,
        }

        self._load_topology(graph=graph, nodes=nodes, edges=edges)

    # ------------------------------------------------------------------
    # Weight & Topology Normalization Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_weights(a: float, b: float, g: float) -> Tuple[float, float, float]:
        a = max(0.0, float(a))
        b = max(0.0, float(b))
        g = max(0.0, float(g))
        total = a + b + g
        if total <= 0.0:
            return (0.50, 0.30, 0.20)
        return (a / total, b / total, g / total)

    @staticmethod
    def _edge_key(u: str, v: str) -> Tuple[str, str]:
        return (str(u), str(v))

    def _same_undirected_edge(self, u1: str, v1: str, u2: str, v2: str) -> bool:
        return (u1 == u2 and v1 == v2) or (u1 == v2 and v1 == u2)

    def _extract_edge_params(self, raw_edge: Any) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]:
        if isinstance(raw_edge, dict):
            u = raw_edge.get("u", raw_edge.get("from", raw_edge.get("source")))
            v = raw_edge.get("v", raw_edge.get("to", raw_edge.get("target")))
            nested = raw_edge.get("params") if isinstance(raw_edge.get("params"), dict) else {}
            merged = {**raw_edge, **nested}
        else:
            u = getattr(raw_edge, "u", getattr(raw_edge, "source", getattr(raw_edge, "from_node", None)))
            v = getattr(raw_edge, "v", getattr(raw_edge, "target", getattr(raw_edge, "to_node", None)))
            nested = getattr(raw_edge, "params", {}) or {}
            merged = {
                "latency": getattr(raw_edge, "latency", nested.get("latency")),
                "distance": getattr(raw_edge, "distance", nested.get("distance")),
                "priority": getattr(raw_edge, "priority", nested.get("priority")),
                "utilization": getattr(raw_edge, "utilization", nested.get("utilization")),
                "weight": getattr(raw_edge, "weight", nested.get("weight")),
                "active": getattr(raw_edge, "active", nested.get("active", True)),
                "bidirectional": getattr(raw_edge, "bidirectional", nested.get("bidirectional", True)),
            }

        if u is None or v is None:
            return None, None, {}

        def _num(val: Any, fallback: float) -> float:
            if val is None or isinstance(val, bool):
                return fallback
            try:
                num = float(val)
                return num if math.isfinite(num) else fallback
            except (TypeError, ValueError):
                return fallback

        latency = max(0.01, _num(merged.get("latency"), self.default_latency))
        distance = max(0.01, _num(merged.get("distance"), _num(merged.get("weight"), self.default_distance)))
        priority = _num(merged.get("priority"), self.default_priority)
        raw_util = _num(merged.get("utilization"), self.default_utilization)
        utilization = max(0.0, min(1.5, raw_util))
        active = bool(merged.get("active", True))
        bidirectional = bool(merged.get("bidirectional", True))

        return (
            str(u),
            str(v),
            {
                "latency": latency,
                "distance": distance,
                "priority": priority,
                "utilization": utilization,
                "active": active,
                "bidirectional": bidirectional,
            },
        )

    def _extract_node_attrs(self, node_id: str, raw_node: Any) -> Dict[str, Any]:
        attrs: Dict[str, Any] = {
            "id": str(node_id),
            "active": True,
            "capacity": 100.0,
            "coords": None,
        }
        if isinstance(raw_node, dict):
            attrs["active"] = bool(raw_node.get("active", not raw_node.get("failed", False)))
            if "capacity" in raw_node:
                try:
                    attrs["capacity"] = float(raw_node["capacity"])
                except (TypeError, ValueError):
                    pass
            # Only store explicit physical coordinates if provided as physical_pos/pos/coords
            for key in ("physical_pos", "pos", "coords"):
                val = raw_node.get(key)
                if isinstance(val, (list, tuple)) and len(val) >= 2:
                    try:
                        attrs["coords"] = tuple(float(x) for x in val[:3])
                        break
                    except (TypeError, ValueError):
                        pass
        elif raw_node is not None:
            attrs["active"] = bool(getattr(raw_node, "active", not getattr(raw_node, "failed", False)))
            cap = getattr(raw_node, "capacity", None)
            if cap is not None:
                try:
                    attrs["capacity"] = float(cap)
                except (TypeError, ValueError):
                    pass
            for attr in ("physical_pos", "pos", "coords"):
                val = getattr(raw_node, attr, None)
                if isinstance(val, (list, tuple)) and len(val) >= 2:
                    try:
                        attrs["coords"] = tuple(float(x) for x in val[:3])
                        break
                    except (TypeError, ValueError):
                        pass
        return attrs

    def _load_topology(
        self,
        graph: Optional[Any] = None,
        nodes: Optional[Any] = None,
        edges: Optional[Any] = None,
    ) -> None:
        self.physical_nodes.clear()
        self.physical_edges.clear()
        self.active_edges.clear()

        src_nodes = nodes
        src_edges = edges

        if graph is not None:
            if isinstance(graph, dict):
                if src_nodes is None:
                    src_nodes = graph.get("nodes")
                if src_edges is None:
                    src_edges = graph.get("edges")
                if not self.gateways and isinstance(graph.get("gateways"), (list, tuple, set)):
                    self.gateways = [str(g) for g in graph["gateways"]]
            else:
                if src_nodes is None:
                    src_nodes = getattr(graph, "nodes", None)
                if src_edges is None:
                    src_edges = getattr(graph, "edges", None)
                if not self.gateways:
                    gw = getattr(graph, "gateways", None)
                    if isinstance(gw, (list, tuple, set)):
                        self.gateways = [str(g) for g in gw]

        if isinstance(src_nodes, dict):
            for nid, ndata in src_nodes.items():
                self.physical_nodes[str(nid)] = self._extract_node_attrs(str(nid), ndata)
        elif isinstance(src_nodes, Iterable):
            for item in src_nodes:
                if isinstance(item, dict) and "id" in item:
                    nid = str(item["id"])
                    self.physical_nodes[nid] = self._extract_node_attrs(nid, item)
                elif item is not None:
                    nid = str(getattr(item, "id", item))
                    self.physical_nodes[nid] = self._extract_node_attrs(nid, item)

        if isinstance(src_edges, Iterable):
            for raw_e in src_edges:
                u, v, params = self._extract_edge_params(raw_e)
                if u is None or v is None:
                    continue
                if u not in self.physical_nodes:
                    self.physical_nodes[u] = self._extract_node_attrs(u, None)
                if v not in self.physical_nodes:
                    self.physical_nodes[v] = self._extract_node_attrs(v, None)

                edge_rec = {
                    "u": u,
                    "v": v,
                    "latency": params["latency"],
                    "distance": params["distance"],
                    "priority": params["priority"],
                    "utilization": params["utilization"],
                    "bidirectional": params["bidirectional"],
                    "active": params["active"],
                    "synthetic": False,
                }
                self.physical_edges.append(copy.deepcopy(edge_rec))
                if edge_rec["active"]:
                    self.active_edges.append(copy.deepcopy(edge_rec))
                else:
                    self.failed_links.add(self._edge_key(u, v))

        for nid, ndata in self.physical_nodes.items():
            if not ndata.get("active", True):
                self.failed_nodes.add(nid)

    # ------------------------------------------------------------------
    # Public Topology & Dynamic Update Methods
    # ------------------------------------------------------------------

    def register_candidate_link(self, candidate: Dict[str, Any]) -> None:
        """Register a physically feasible candidate link for topology reconstruction."""
        u = candidate.get("u", candidate.get("from", candidate.get("source")))
        v = candidate.get("v", candidate.get("to", candidate.get("target")))
        if u is None or v is None:
            return
        rec = {
            "u": str(u),
            "v": str(v),
            "latency": float(candidate.get("latency", self.default_latency)),
            "distance": float(candidate.get("distance", self.default_distance)),
            "priority": float(candidate.get("priority", self.default_priority)),
            "utilization": float(candidate.get("utilization", self.default_utilization)),
            "range": float(candidate["range"]) if candidate.get("range") is not None else None,
            "capacity": float(candidate.get("capacity", 100.0)),
            "bidirectional": bool(candidate.get("bidirectional", True)),
        }
        self.candidate_links.append(rec)

    def update_edge_state(
        self,
        u: str,
        v: str,
        *,
        latency: Optional[float] = None,
        distance: Optional[float] = None,
        priority: Optional[float] = None,
        utilization: Optional[float] = None,
    ) -> None:
        """Dynamically update latency, distance, priority, or utilization on an edge."""
        su, sv = str(u), str(v)
        for edge_list in (self.physical_edges, self.active_edges):
            for e in edge_list:
                if self._same_undirected_edge(e["u"], e["v"], su, sv):
                    if latency is not None:
                        e["latency"] = max(0.01, float(latency))
                    if distance is not None:
                        e["distance"] = max(0.01, float(distance))
                    if priority is not None:
                        e["priority"] = float(priority)
                    if utilization is not None:
                        e["utilization"] = max(0.0, min(1.5, float(utilization)))

    def adapt_coefficients(
        self,
        *,
        avg_latency: Optional[float] = None,
        avg_utilization: Optional[float] = None,
        ref_latency: float = 20.0,
        ref_utilization: float = 0.70,
    ) -> Tuple[float, float, float]:
        """Adapt (alpha, beta, gamma) so latency/congestion rise when stressed and distance rises when stable."""
        if avg_latency is None:
            avg_latency = (
                sum(e["latency"] for e in self.active_edges) / len(self.active_edges)
                if self.active_edges
                else self.default_latency
            )
        if avg_utilization is None:
            avg_utilization = (
                sum(e["utilization"] for e in self.active_edges) / len(self.active_edges)
                if self.active_edges
                else self.default_utilization
            )

        lat_ratio = max(0.0, min(2.0, float(avg_latency) / max(1e-6, float(ref_latency))))
        util_ratio = max(0.0, min(2.0, float(avg_utilization) / max(1e-6, float(ref_utilization))))

        a0, b0, g0 = self.base_weights
        alpha_raw = a0 * (0.65 + 0.75 * lat_ratio)
        gamma_raw = g0 * (0.65 + 0.85 * util_ratio)
        # When both latency and congestion are low/stable, increase relative weight of distance
        stability = max(0.0, 1.0 - 0.5 * (lat_ratio + util_ratio))
        beta_raw = b0 * (0.85 + 0.90 * stability)

        self.alpha, self.beta, self.gamma = self._normalize_weights(alpha_raw, beta_raw, gamma_raw)
        return (self.alpha, self.beta, self.gamma)

    # ------------------------------------------------------------------
    # Multi-Objective Cost & Dijkstra Shortest Path
    # ------------------------------------------------------------------

    def _edge_cost(
        self,
        edge: Dict[str, Any],
        max_latency: float,
        max_distance: float,
        max_utilization: float,
    ) -> float:
        """Compute normalized cost C_e(t) = alpha*L_hat + beta*D_hat + gamma*U_hat (priority excluded)."""
        l_norm = max(0.0, float(edge["latency"])) / max(1e-6, max_latency)
        d_norm = max(0.0, float(edge["distance"])) / max(1e-6, max_distance)
        u_norm = max(0.0, float(edge["utilization"])) / max(1e-6, max_utilization)
        cost = self.alpha * l_norm + self.beta * d_norm + self.gamma * u_norm
        return cost if math.isfinite(cost) else float("inf")

    @staticmethod
    def _extract_required_priority(packet: Optional[Any]) -> Optional[float]:
        if packet is None:
            return None
        if isinstance(packet, dict):
            for key in ("required_priority", "min_priority", "priority_req", "p_req"):
                if key in packet and packet[key] is not None:
                    try:
                        return float(packet[key])
                    except (TypeError, ValueError):
                        return None
            return None
        for attr in ("required_priority", "min_priority", "priority_req", "p_req"):
            val = getattr(packet, attr, None)
            if val is not None:
                try:
                    return float(val)
                except (TypeError, ValueError):
                    return None
        return None

    def _edge_eligible(self, edge: Dict[str, Any], req_priority: Optional[float]) -> bool:
        u, v = edge["u"], edge["v"]
        if u in self.failed_nodes or v in self.failed_nodes:
            return False
        if self._edge_key(u, v) in self.failed_links or self._edge_key(v, u) in self.failed_links:
            return False
        if not edge.get("active", True):
            return False
        if req_priority is not None and float(edge.get("priority", self.default_priority)) < req_priority:
            return False
        return True

    def _dijkstra(
        self,
        source: str,
        destination: str,
        req_priority: Optional[float],
        edges_pool: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Optional[List[str]], float]:
        """Find minimum-cost simple path using heapq Dijkstra over eligible edges."""
        if source == destination:
            if source in self.failed_nodes:
                return None, float("inf")
            return [source], 0.0

        pool = edges_pool if edges_pool is not None else self.active_edges
        eligible = [e for e in pool if self._edge_eligible(e, req_priority)]
        if not eligible:
            return None, float("inf")

        max_lat = max([self.default_latency] + [float(e["latency"]) for e in eligible])
        max_dist = max([self.default_distance] + [float(e["distance"]) for e in eligible])
        max_util = max([self.default_utilization] + [float(e["utilization"]) for e in eligible])

        adj: Dict[str, List[Tuple[str, float]]] = {}
        for e in eligible:
            c = self._edge_cost(e, max_lat, max_dist, max_util)
            if not math.isfinite(c):
                continue
            u, v = e["u"], e["v"]
            adj.setdefault(u, []).append((v, c))
            if e.get("bidirectional", True):
                adj.setdefault(v, []).append((u, c))

        if source not in adj or destination not in adj:
            return None, float("inf")

        dist: Dict[str, float] = {source: 0.0}
        parent: Dict[str, Optional[str]] = {source: None}
        pq: List[Tuple[float, str]] = [(0.0, source)]
        visited: Set[str] = set()

        while pq:
            cur_cost, node = heapq.heappop(pq)
            if node in visited:
                continue
            visited.add(node)

            if node == destination:
                path: List[str] = []
                cur: Optional[str] = destination
                while cur is not None:
                    path.append(cur)
                    cur = parent[cur]
                path.reverse()
                return path, cur_cost

            for nxt, w in adj.get(node, []):
                if nxt in visited:
                    continue
                new_cost = cur_cost + w
                if new_cost < dist.get(nxt, float("inf")):
                    dist[nxt] = new_cost
                    parent[nxt] = node
                    heapq.heappush(pq, (new_cost, nxt))

        return None, float("inf")

    # ------------------------------------------------------------------
    # Self-Healing & Topology Reconstruction (Stages A, B, C, D)
    # ------------------------------------------------------------------

    def _connected_component(self, start: str) -> Set[str]:
        if start in self.failed_nodes:
            return set()
        seen: Set[str] = {start}
        stack: List[str] = [start]
        while stack:
            cur = stack.pop()
            for e in self.active_edges:
                if not self._edge_eligible(e, None):
                    continue
                u, v = e["u"], e["v"]
                if u == cur and v not in seen:
                    seen.add(v)
                    stack.append(v)
                elif e.get("bidirectional", True) and v == cur and u not in seen:
                    seen.add(u)
                    stack.append(u)
        return seen

    @staticmethod
    def _euclidean_dist(p1: Tuple[float, ...], p2: Tuple[float, ...]) -> float:
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(p1, p2)))

    def _discover_feasible_candidates(
        self,
        comp_source: Set[str],
        req_priority: Optional[float],
    ) -> List[Dict[str, Any]]:
        """Stage B: Discover physically feasible candidate links bridging comp_source to outside nodes."""
        feasible: List[Dict[str, Any]] = []

        # 1. Evaluate explicitly registered candidate links
        for cand in self.candidate_links:
            u, v = cand["u"], cand["v"]
            if u in self.failed_nodes or v in self.failed_nodes:
                continue
            in_u = u in comp_source
            in_v = v in comp_source
            if in_u == in_v:
                continue
            if req_priority is not None and float(cand.get("priority", self.default_priority)) < req_priority:
                continue
            if float(cand.get("utilization", self.default_utilization)) >= 1.0:
                continue
            if float(cand.get("capacity", 100.0)) <= 0.0:
                continue

            dist_val = float(cand.get("distance", self.default_distance))
            rng = cand.get("range") if cand.get("range") is not None else self.max_radio_range
            if rng is not None and dist_val > float(rng):
                continue

            feasible.append(
                {
                    "u": u if in_u else v,
                    "v": v if in_u else u,
                    "latency": max(0.01, float(cand.get("latency", self.default_latency))),
                    "distance": max(0.01, dist_val),
                    "priority": float(cand.get("priority", self.default_priority)),
                    "utilization": max(0.0, min(1.0, float(cand.get("utilization", self.default_utilization)))),
                    "bidirectional": bool(cand.get("bidirectional", True)),
                    "active": True,
                    "synthetic": True,
                }
            )

        # 2. If physical coordinates and a radio range are explicitly given on nodes, evaluate geometric range
        if self.max_radio_range is not None:
            for src_n in comp_source:
                n_src = self.physical_nodes.get(src_n, {})
                c_src = n_src.get("coords")
                if not c_src:
                    continue
                for dst_n, n_dst in self.physical_nodes.items():
                    if dst_n in comp_source or dst_n in self.failed_nodes:
                        continue
                    c_dst = n_dst.get("coords")
                    if not c_dst or len(c_src) != len(c_dst):
                        continue
                    d = self._euclidean_dist(c_src, c_dst)
                    if d <= self.max_radio_range:
                        already = any(
                            self._same_undirected_edge(x["u"], x["v"], src_n, dst_n) for x in feasible
                        )
                        if not already:
                            feasible.append(
                                {
                                    "u": src_n,
                                    "v": dst_n,
                                    "latency": max(0.01, self.default_latency + 0.1 * d),
                                    "distance": max(0.01, d),
                                    "priority": self.default_priority,
                                    "utilization": self.default_utilization,
                                    "bidirectional": True,
                                    "active": True,
                                    "synthetic": True,
                                }
                            )

        return feasible

    def recover_topology(
        self,
        source: str,
        destination: str,
        packet: Optional[Any] = None,
    ) -> Optional[List[str]]:
        """Execute Stage A (existing alt route) -> Stage B (neighbor discovery) -> Stage C (link establishment)."""
        src = str(source)
        dst = str(destination)
        req_priority = self._extract_required_priority(packet)

        self.metrics["recovery_attempts"] += 1
        self._last_recovery_status = "attempting"

        # Stage A: Check if an existing active path already exists
        path_a, _ = self._dijkstra(src, dst, req_priority, self.active_edges)
        if path_a is not None:
            self._last_recovery_status = "recovered_existing_path"
            self.metrics["successful_topology_recoveries"] += 1
            return path_a

        # Stage B: Identify source component and discover feasible candidate links
        comp = self._connected_component(src)
        if not comp:
            self._last_recovery_status = "source_node_unavailable"
            self.metrics["failed_connection_attempts"] += 1
            return None

        candidates = self._discover_feasible_candidates(comp, req_priority)
        if not candidates:
            self._last_recovery_status = "no_feasible_candidate_link"
            self.metrics["failed_connection_attempts"] += 1
            return None

        # Stage C: Score each candidate by establishing it in a trial topology and running Dijkstra
        best_candidate: Optional[Dict[str, Any]] = None
        best_path: Optional[List[str]] = None
        best_score = float("inf")

        for cand in candidates:
            trial_edges = [copy.deepcopy(e) for e in self.active_edges] + [copy.deepcopy(cand)]
            trial_path, trial_cost = self._dijkstra(src, dst, req_priority, trial_edges)
            if trial_path is not None and trial_cost < best_score:
                best_score = trial_cost
                best_candidate = cand
                best_path = trial_path

        if best_candidate is None or best_path is None:
            self._last_recovery_status = "candidate_path_unreachable"
            self.metrics["failed_connection_attempts"] += 1
            return None

        # Commit established connection to active & physical topology
        self.active_edges.append(copy.deepcopy(best_candidate))
        self.physical_edges.append(copy.deepcopy(best_candidate))
        self.metrics["new_connections_established"] += 1
        self.metrics["successful_topology_recoveries"] += 1
        self._last_recovery_status = f"link_established:{best_candidate['u']}-{best_candidate['v']}"

        # Verify connectivity on updated active topology
        verified_path, _ = self._dijkstra(src, dst, req_priority, self.active_edges)
        return verified_path

    def handle_failure(self, node: Optional[str] = None, link: Optional[Any] = None) -> None:
        """Handle node or link failure without erasing physical topology history."""
        if node is not None:
            nid = str(node)
            if nid not in self.failed_nodes:
                self.failed_nodes.add(nid)
                self.metrics["node_failures_detected"] += 1
            if nid in self.physical_nodes:
                self.physical_nodes[nid]["active"] = False
            self.active_edges = [
                e for e in self.active_edges if e["u"] != nid and e["v"] != nid
            ]

        if link is not None:
            if isinstance(link, (list, tuple)) and len(link) >= 2:
                u, v = str(link[0]), str(link[1])
            elif isinstance(link, dict):
                u = str(link.get("u", link.get("from")))
                v = str(link.get("v", link.get("to")))
            else:
                u, v = "", ""

            if u and v:
                key = self._edge_key(u, v)
                if key not in self.failed_links and self._edge_key(v, u) not in self.failed_links:
                    self.failed_links.add(key)
                    self.metrics["link_failures_detected"] += 1
                self.recovering_links.discard(key)
                self.recovering_links.discard((v, u))
                self.active_edges = [
                    e for e in self.active_edges if not self._same_undirected_edge(e["u"], e["v"], u, v)
                ]

    def restore(self, node: Optional[str] = None, link: Optional[Any] = None) -> None:
        """Stage D: Validate and restore a previously failed node or link."""
        if node is not None:
            nid = str(node)
            self.failed_nodes.discard(nid)
            if nid in self.physical_nodes:
                self.physical_nodes[nid]["active"] = True
            # Restore any physical edges incident to nid whose other endpoint and link are healthy
            for pe in self.physical_edges:
                u, v = pe["u"], pe["v"]
                if (u == nid or v == nid) and u not in self.failed_nodes and v not in self.failed_nodes:
                    k1, k2 = self._edge_key(u, v), self._edge_key(v, u)
                    if k1 not in self.failed_links and k2 not in self.failed_links:
                        if not any(self._same_undirected_edge(ae["u"], ae["v"], u, v) for ae in self.active_edges):
                            restored = copy.deepcopy(pe)
                            restored["active"] = True
                            self.active_edges.append(restored)

        if link is not None:
            if isinstance(link, (list, tuple)) and len(link) >= 2:
                u, v = str(link[0]), str(link[1])
            elif isinstance(link, dict):
                u = str(link.get("u", link.get("from")))
                v = str(link.get("v", link.get("to")))
            else:
                u, v = "", ""

            if u and v:
                k1, k2 = self._edge_key(u, v), self._edge_key(v, u)
                self.recovering_links.add(k1)
                self.failed_links.discard(k1)
                self.failed_links.discard(k2)
                self.recovering_links.discard(k1)
                self.recovering_links.discard(k2)

                if u not in self.failed_nodes and v not in self.failed_nodes:
                    for pe in self.physical_edges:
                        if self._same_undirected_edge(pe["u"], pe["v"], u, v):
                            if not any(self._same_undirected_edge(ae["u"], ae["v"], u, v) for ae in self.active_edges):
                                restored = copy.deepcopy(pe)
                                restored["active"] = True
                                self.active_edges.append(restored)
                            break

    # ------------------------------------------------------------------
    # Primary Routing Interface
    # ------------------------------------------------------------------

    def _path_latency(self, path: List[str]) -> float:
        total = 0.0
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            for e in self.active_edges:
                if self._same_undirected_edge(e["u"], e["v"], a, b):
                    total += float(e["latency"])
                    break
        return total

    def _path_satisfies_priority(self, path: List[str], req_priority: Optional[float]) -> bool:
        if req_priority is None:
            return True
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            matched = False
            for e in self.active_edges:
                if self._same_undirected_edge(e["u"], e["v"], a, b):
                    matched = True
                    if float(e.get("priority", self.default_priority)) < req_priority:
                        return False
                    break
            if not matched:
                return False
        return True

    def route(
        self,
        source: str,
        destination: Optional[str] = None,
        packet: Optional[Any] = None,
    ) -> Optional[List[str]]:
        """Compute priority-compliant multi-objective route with hysteresis and self-healing."""
        self.metrics["total_routing_requests"] += 1

        src = str(source)
        dst = str(destination) if destination is not None else (self.gateways[0] if self.gateways else src)
        req_priority = self._extract_required_priority(packet)

        path, new_cost = self._dijkstra(src, dst, req_priority, self.active_edges)

        if path is None and self.auto_recover:
            path = self.recover_topology(src, dst, packet=packet)
            if path is not None:
                _, new_cost = self._dijkstra(src, dst, req_priority, self.active_edges)

        if path is None:
            self.metrics["failed_routes"] += 1
            return None

        # Enforce zero priority violations on returned routes
        if not self._path_satisfies_priority(path, req_priority):
            self.metrics["priority_violations"] += 1
            self.metrics["failed_routes"] += 1
            return None

        pair = (src, dst)
        prev_entry = self._last_routes.get(pair)
        chosen_path = path
        chosen_cost = new_cost

        if prev_entry is not None:
            prev_path: List[str] = prev_entry["path"]
            prev_cost: float = prev_entry["cost"]
            # Check if previous path is still valid and satisfies priority
            prev_still_valid = self._path_satisfies_priority(prev_path, req_priority) and all(
                n not in self.failed_nodes for n in prev_path
            )
            if prev_still_valid:
                for i in range(len(prev_path) - 1):
                    a, b = prev_path[i], prev_path[i + 1]
                    if not any(self._same_undirected_edge(e["u"], e["v"], a, b) for e in self.active_edges):
                        prev_still_valid = False
                        break

            if prev_path != path:
                if prev_still_valid and math.isfinite(prev_cost) and math.isfinite(new_cost):
                    # Hysteresis check: switch only if new cost is meaningfully lower
                    if new_cost >= (1.0 - self.hysteresis) * prev_cost:
                        chosen_path = prev_path
                        chosen_cost = prev_cost
                    else:
                        self.metrics["reroutes"] += 1
                else:
                    # Hard failure or invalidity overrides hysteresis immediately
                    self.metrics["reroutes"] += 1

        self._last_routes[pair] = {"path": list(chosen_path), "cost": chosen_cost}
        self.metrics["successful_routes"] += 1

        hops = max(0, len(chosen_path) - 1)
        lat = self._path_latency(chosen_path)
        self._hops_recorded.append(hops)
        self._latencies_recorded.append(lat)
        self.metrics["average_hop_count"] = sum(self._hops_recorded) / len(self._hops_recorded)
        self.metrics["average_route_latency"] = sum(self._latencies_recorded) / len(self._latencies_recorded)

        return list(chosen_path)

    def get_next_hop(
        self,
        source: str,
        destination: Optional[str] = None,
        packet: Optional[Any] = None,
    ) -> Optional[str]:
        """Return immediate next hop along the computed route, or None if unreachable."""
        path = self.route(source, destination=destination, packet=packet)
        if not path or len(path) < 2:
            return None
        return path[1]

    def record_packet_result(
        self,
        delivered: bool,
        critical: bool = False,
        latency: float = 0.0,
        hops: int = 0,
        battery_consumed: float = 0.0,
    ) -> None:
        if delivered:
            self.metrics["packets_delivered"] += 1
        else:
            self.metrics["packets_dropped"] += 1
        if critical:
            self.metrics["critical_packets"] += 1
        self.metrics["battery_consumed"] += max(0.0, float(battery_consumed))
        if latency > 0.0:
            self._latencies_recorded.append(float(latency))
            self.metrics["average_route_latency"] = sum(self._latencies_recorded) / len(self._latencies_recorded)
        if hops > 0:
            self._hops_recorded.append(int(hops))
            self.metrics["average_hop_count"] = sum(self._hops_recorded) / len(self._hops_recorded)

    def get_metrics(self) -> Dict[str, Any]:
        out = dict(self.metrics)
        out["last_recovery_status"] = self._last_recovery_status
        out["coefficients"] = {
            "alpha": round(self.alpha, 4),
            "beta": round(self.beta, 4),
            "gamma": round(self.gamma, 4),
        }
        return out

    # Compatibility aliases
    compute_route = route
    next_hop = get_next_hop
    metrics = get_metrics


# ======================================================================
# Standalone Verification Suite (Runs only when executed directly)
# ======================================================================

def _build_sample_graph() -> Dict[str, Any]:
    return {
        "nodes": {
            "Node 1": {"active": True},
            "Node 2": {"active": True},
            "Node 3": {"active": True},
            "Node 9": {"active": True},
            "Core": {"active": True},
        },
        "edges": [
            # Fast, low-priority path via Node 1
            {
                "u": "Node 1",
                "v": "Core",
                "params": {"latency": 3.0, "distance": 6.0, "priority": 1, "utilization": 0.2},
            },
            # Higher-priority, slightly longer path via Node 3
            {
                "u": "Node 1",
                "v": "Node 3",
                "params": {"latency": 5.0, "distance": 8.0, "priority": 5, "utilization": 0.25},
            },
            {
                "u": "Node 3",
                "v": "Core",
                "params": {"latency": 5.0, "distance": 8.0, "priority": 5, "utilization": 0.25},
            },
            # Isolated branch: Node 9 -> Node 2 -> Core
            {
                "u": "Node 9",
                "v": "Node 2",
                "params": {"latency": 4.0, "distance": 7.0, "priority": 4, "utilization": 0.2},
            },
            {
                "u": "Node 2",
                "v": "Core",
                "params": {"latency": 6.0, "distance": 10.0, "priority": 4, "utilization": 0.3},
            },
        ],
    }


def _run_standalone_tests() -> None:
    # Test 1: Normal routing selects lowest combined normalized cost
    g1 = _build_sample_graph()
    algo1 = Algorithm(graph=g1)
    p1 = algo1.route("Node 1", "Core")
    assert p1 == ["Node 1", "Core"], f"Test 1 failed: got {p1}"

    # Test 2: Priority restriction rejects low-priority direct link (priority 1 < req 4)
    p2 = algo1.route("Node 1", "Core", packet={"required_priority": 4})
    assert p2 == ["Node 1", "Node 3", "Core"], f"Test 2 failed: got {p2}"
    assert algo1.get_metrics()["priority_violations"] == 0

    # Test 3: Link failure discovers alternative existing route
    g3 = _build_sample_graph()
    algo3 = Algorithm(graph=g3)
    p3_before = algo3.route("Node 1", "Core")
    assert p3_before == ["Node 1", "Core"]
    algo3.handle_failure(link=("Node 1", "Core"))
    p3_after = algo3.route("Node 1", "Core")
    assert p3_after == ["Node 1", "Node 3", "Core"], f"Test 3 failed: got {p3_after}"

    # Test 4: Node failure excludes all incident edges
    g4 = _build_sample_graph()
    algo4 = Algorithm(graph=g4)
    algo4.handle_failure(node="Node 3")
    p4 = algo4.route("Node 1", "Core", packet={"required_priority": 4})
    assert p4 is None, f"Test 4 failed: expected None when Node 3 down and priority=4, got {p4}"

    # Test 5: Complete isolation (Node 9 via Node 2) + feasible candidate link recovery
    g5 = _build_sample_graph()
    algo5 = Algorithm(
        graph=g5,
        candidate_links=[
            {"u": "Node 9", "v": "Node 3", "latency": 6.0, "distance": 9.0, "priority": 4, "utilization": 0.25}
        ],
    )
    assert algo5.route("Node 9", "Core") == ["Node 9", "Node 2", "Core"]
    algo5.handle_failure(node="Node 2")
    p5_recovered = algo5.route("Node 9", "Core", packet={"required_priority": 4})
    assert p5_recovered == ["Node 9", "Node 3", "Core"], f"Test 5 failed: got {p5_recovered}"
    assert algo5.get_metrics()["new_connections_established"] == 1

    # Test 6: Impossible physical connection (out of max_radio_range) reports failure without inventing links
    g6 = _build_sample_graph()
    algo6 = Algorithm(
        graph=g6,
        max_radio_range=5.0,
        candidate_links=[
            {"u": "Node 9", "v": "Node 3", "latency": 6.0, "distance": 12.0, "priority": 4, "utilization": 0.2}
        ],
    )
    algo6.handle_failure(node="Node 2")
    p6 = algo6.route("Node 9", "Core")
    assert p6 is None, f"Test 6 failed: expected None, got {p6}"
    assert algo6.get_metrics()["new_connections_established"] == 0

    # Test 7: Dynamic latency shifts preference to better alternative
    g7 = {
        "nodes": {"S": {}, "A": {}, "B": {}, "D": {}},
        "edges": [
            {"u": "S", "v": "A", "params": {"latency": 4.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "A", "v": "D", "params": {"latency": 4.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "S", "v": "B", "params": {"latency": 8.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "B", "v": "D", "params": {"latency": 8.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
        ],
    }
    algo7 = Algorithm(graph=g7, hysteresis=0.05)
    assert algo7.route("S", "D") == ["S", "A", "D"]
    algo7.update_edge_state("S", "A", latency=40.0)
    assert algo7.route("S", "D") == ["S", "B", "D"]

    # Test 8: Hysteresis prevents route oscillation on small latency fluctuations
    g8 = {
        "nodes": {"S": {}, "A": {}, "B": {}, "D": {}},
        "edges": [
            {"u": "S", "v": "A", "params": {"latency": 10.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "A", "v": "D", "params": {"latency": 10.0, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "S", "v": "B", "params": {"latency": 9.6, "distance": 10.0, "priority": 1, "utilization": 0.2}},
            {"u": "B", "v": "D", "params": {"latency": 9.6, "distance": 10.0, "priority": 1, "utilization": 0.2}},
        ],
    }
    algo8 = Algorithm(graph=g8, hysteresis=0.15)
    assert algo8.route("S", "D") == ["S", "A", "D"]
    reroutes_before = algo8.get_metrics()["reroutes"]
    _ = algo8.route("S", "D")
    assert algo8.get_metrics()["reroutes"] == reroutes_before

    # Test 9: Link restoration re-enables previously failed link
    g9 = _build_sample_graph()
    algo9 = Algorithm(graph=g9, hysteresis=0.0)
    algo9.handle_failure(link=("Node 1", "Core"))
    assert algo9.route("Node 1", "Core") == ["Node 1", "Node 3", "Core"]
    algo9.restore(link=("Node 1", "Core"))
    assert algo9.route("Node 1", "Core") == ["Node 1", "Core"]

    print("All 9 DAPR standalone tests passed.")


if __name__ == "__main__":
    _run_standalone_tests()