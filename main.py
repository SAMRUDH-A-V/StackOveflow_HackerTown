import heapq
import math
import random
import re
import tkinter as tk
from tkinter import colorchooser, simpledialog, ttk

from algo1 import Algorithm as Algorithm1
from algo2 import Algorithm as Algorithm2
from algo3 import Algorithm as Algorithm3
from custom_algo1 import Algorithm as Algorithm4

import custom_algo1  


class InteractiveNetworkGraph:

  def __init__(self, root):
    self.root = root
    self.root.title("Interactive Network Graph Builder")
    self.root.geometry("1380x800")
    self.root.minsize(1000, 650)

    # Plain deep color theme
    self.bg_color = "#0B0F19"
    self.toolbar_color = "#111827"
    self.edge_color = "#64748B"
    self.pill_bg = "#1E293B"
    self.pill_border = "#334155"

    # Data storage
    self.nodes = (
        {}
    )  # id: {"x": float, "y": float, "color": str, "radius": int, "oval": id, "text": id}
    self.edges = (
        []
    )  # list of dicts: {"u": id, "v": id, "params": dict, "line": id, "pill": id, "text": id}
    self.node_counter = 1
    self._visual_algorithm = None
    self._visual_signature = None
    self._failed_nodes = set()
    self._failed_links = set()
    self._active_path = []
    self._visual_reroutes = 0
    self._visual_packet_count = 0
    self._demo_attribute_overrides = {}
    self._comparison_results = {}
    self._comparison_baseline = None
    self._comparison_refresh_suspended = True
    self._comparison_collapsed = False

    # Interaction states
    self.drag_node_id = None
    self.connect_start_id = None
    self.temp_line = None
    self.drag_moved = False

    self._setup_ui()
    self._seed_initial_graph()
    self._comparison_refresh_suspended = False
    self._refresh_comparison()

  def _setup_ui(self):
    # Top Control Toolbar
    toolbar = tk.Frame(self.root, bg=self.toolbar_color, height=55, pady=8)
    toolbar.pack(side=tk.TOP, fill=tk.X)

    btn_style = {
        "bg": "#2563EB",
        "fg": "#FFFFFF",
        "activebackground": "#1D4ED8",
        "activeforeground": "#FFFFFF",
        "font": ("Segoe UI", 10, "bold"),
        "relief": tk.FLAT,
        "padx": 14,
        "pady": 6,
        "cursor": "hand2",
    }

    add_btn = tk.Button(
        toolbar, text="+ Add New Node", command=self.add_node_prompt, **btn_style
    )
    add_btn.pack(side=tk.LEFT, padx=15)

    clear_btn = tk.Button(
        toolbar,
        text="Clear Canvas",
        command=self.clear_canvas,
        bg="#374151",
        fg="#F9FAFB",
        activebackground="#4B5563",
        activeforeground="#FFFFFF",
        font=("Segoe UI", 10),
        relief=tk.FLAT,
        padx=12,
        pady=6,
        cursor="hand2",
    )
    clear_btn.pack(side=tk.LEFT, padx=5)

    demo_btn = tk.Button(
        toolbar,
        text="Load Algo Compare Demo",
        command=self.load_algo_compare_demo,
        bg="#0F766E",
        fg="#FFFFFF",
        activebackground="#115E59",
        activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"),
        relief=tk.FLAT,
        padx=10,
        pady=6,
        cursor="hand2",
    )
    demo_btn.pack(side=tk.LEFT, padx=5)

    # Quick controls legend
    help_text = (
        "Left-Drag Node: Move  |  Right-Drag (or Shift+Drag) Node → Node: Connect  |  "
        "Click Node: Change Color  |  Click Edge/Weight: Edit Parameters"
    )
    help_label = tk.Label(
        toolbar,
        text=help_text,
        bg=self.toolbar_color,
        fg="#94A3B8",
        font=("Segoe UI", 9),
    )
    help_label.pack(side=tk.RIGHT, padx=15)

    runner = tk.Frame(self.root, bg="#0F172A", pady=5)
    runner.pack(side=tk.TOP, fill=tk.X)

    self.algorithm_var = tk.StringVar(value="Algo 1 - CW-BPR")
    self.source_var = tk.StringVar()
    self.destination_var = tk.StringVar()
    self.selected_node_var = tk.StringVar()
    self.traffic_class_var = tk.StringVar(value="Node Default")

    self._runner_combobox(runner, "Algorithm", self.algorithm_var, (
        "Algo 1 - CW-BPR", "Algo 2 - HLR", "Algo 3 - PAGD", "Algo 4 - ACMRH"
    ), width=13)
    self.source_combo = self._runner_combobox(runner, "From", self.source_var, (), width=9)
    self.destination_combo = self._runner_combobox(
        runner, "Gateway / To", self.destination_var, (), width=9
    )
    self.traffic_combo = self._runner_combobox(
        runner, "Traffic", self.traffic_class_var,
        ("Node Default", "Critical", "Standard", "Bulk"), width=10,
    )
    tk.Button(
        runner, text="Run Visual Step", command=self.run_visual_step,
        bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8",
        relief=tk.FLAT, padx=9, pady=4, cursor="hand2",
    ).pack(side=tk.LEFT, padx=(8, 4))

    self.failed_node_combo = self._runner_combobox(
        runner, "Node", self.selected_node_var, (), width=9
    )
    tk.Button(
        runner, text="Fail Selected", command=self.fail_selected_node,
        bg="#B45309", fg="#FFFFFF", activebackground="#92400E",
        relief=tk.FLAT, padx=8, pady=4, cursor="hand2",
    ).pack(side=tk.LEFT, padx=3)
    tk.Button(
        runner, text="Fail Random", command=self.fail_random_node,
        bg="#B91C1C", fg="#FFFFFF", activebackground="#991B1B",
        relief=tk.FLAT, padx=8, pady=4, cursor="hand2",
    ).pack(side=tk.LEFT, padx=3)
    tk.Button(
        runner, text="Reset Test", command=self.reset_visual_test,
        bg="#374151", fg="#F9FAFB", activebackground="#4B5563",
        relief=tk.FLAT, padx=8, pady=4, cursor="hand2",
    ).pack(side=tk.LEFT, padx=3)

    self.status_var = tk.StringVar(value="Choose a route and run a visual step.")
    status_bar = tk.Frame(self.root, bg="#111827", padx=12, pady=4)
    status_bar.pack(side=tk.TOP, fill=tk.X)
    tk.Label(
        status_bar, textvariable=self.status_var, bg="#111827", fg="#CBD5E1",
        font=("Segoe UI", 9), anchor="w",
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)
    self.metrics_label = tk.Label(
        status_bar, text="Delivery 0% | Reroutes 0 | Active 0 | Failed 0",
        bg="#111827", fg="#94A3B8", font=("Segoe UI", 9), anchor="e",
    )
    self.metrics_label.pack(side=tk.RIGHT, padx=(8, 0))

    # The canvas and comparison dock share the expandable content row.
    content = tk.Frame(self.root, bg=self.bg_color)
    content.pack(fill=tk.BOTH, expand=True)
    self.comparison_panel = tk.Frame(
        content, bg="#111827", width=370, padx=10, pady=8
    )
    self.comparison_panel.pack(side=tk.RIGHT, fill=tk.Y)
    self.comparison_panel.pack_propagate(False)
    self._build_comparison_panel()

    self.comparison_rail = tk.Frame(content, bg="#111827", width=30)
    self.comparison_rail.pack_propagate(False)
    tk.Button(
        self.comparison_rail, text="›", command=self.toggle_comparison_panel,
        bg="#1E293B", fg="#E2E8F0", activebackground="#334155",
        relief=tk.FLAT, font=("Segoe UI", 13, "bold"), cursor="hand2",
    ).pack(fill=tk.X, pady=4)
    self.comparison_rail.pack_forget()

    # Main Deep-Colored Canvas
    self.canvas = tk.Canvas(
        content, bg=self.bg_color, highlightthickness=0, cursor="arrow"
    )
    self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    self.source_combo.bind("<<ComboboxSelected>>", self._on_comparison_input_change)
    self.destination_combo.bind("<<ComboboxSelected>>", self._on_comparison_input_change)
    self.traffic_combo.bind("<<ComboboxSelected>>", self._on_comparison_input_change)

    # Canvas mouse bindings
    self.canvas.bind("<ButtonPress-1>", self.on_left_press)
    self.canvas.bind("<B1-Motion>", self.on_left_drag)
    self.canvas.bind("<ButtonRelease-1>", self.on_left_release)

    # Right-click (Button-3 on Windows/Linux, Button-2 on some macOS setups) for drag-to-connect
    self.canvas.bind("<ButtonPress-3>", self.on_connect_press)
    self.canvas.bind("<B3-Motion>", self.on_connect_drag)
    self.canvas.bind("<ButtonRelease-3>", self.on_connect_release)
    self.canvas.bind("<ButtonPress-2>", self.on_connect_press)
    self.canvas.bind("<B2-Motion>", self.on_connect_drag)
    self.canvas.bind("<ButtonRelease-2>", self.on_connect_release)

  def _build_comparison_panel(self):
    header = tk.Frame(self.comparison_panel, bg="#111827")
    header.pack(fill=tk.X, pady=(0, 5))
    tk.Label(
        header, text="Algorithm Comparison", bg="#111827", fg="#F8FAFC",
        font=("Segoe UI", 12, "bold"),
    ).pack(side=tk.LEFT)
    tk.Button(
        header, text="Refresh", command=self._refresh_comparison,
        bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8",
        relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
    ).pack(side=tk.RIGHT, padx=(4, 0))
    tk.Button(
        header, text="−", command=self.toggle_comparison_panel,
        bg="#374151", fg="#FFFFFF", activebackground="#4B5563",
        relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
    ).pack(side=tk.RIGHT)

    self.comparison_endpoints_label = tk.Label(
        self.comparison_panel, text="Select source, target, and traffic mode.",
        bg="#111827", fg="#94A3B8", font=("Segoe UI", 8), anchor="w",
        justify=tk.LEFT, wraplength=345,
    )
    self.comparison_endpoints_label.pack(fill=tk.X, pady=(0, 4))

    self.comparison_chart = tk.Canvas(
        self.comparison_panel, height=350, bg="#0B1220",
        highlightthickness=1, highlightbackground="#263244",
    )
    self.comparison_chart.pack(fill=tk.X, pady=(0, 7))
    self.comparison_chart.bind("<Configure>", self._draw_comparison_chart)

    tk.Label(
        self.comparison_panel, text="Improvement vs. weight-shortest baseline",
        bg="#111827", fg="#CBD5E1", font=("Segoe UI", 9, "bold"), anchor="w",
    ).pack(fill=tk.X, pady=(1, 2))
    self.comparison_percent_label = tk.Label(
        self.comparison_panel, text="Refresh comparison to evaluate the graph.",
        bg="#111827", fg="#94A3B8", font=("Consolas", 8), anchor="w",
        justify=tk.LEFT, wraplength=345,
    )
    self.comparison_percent_label.pack(fill=tk.X, pady=(0, 6))

    tk.Label(
        self.comparison_panel, text="Better in what terms",
        bg="#111827", fg="#CBD5E1", font=("Segoe UI", 9, "bold"), anchor="w",
    ).pack(fill=tk.X, pady=(1, 2))
    self.comparison_summary_label = tk.Label(
        self.comparison_panel, text="No evaluation yet.",
        bg="#111827", fg="#E2E8F0", font=("Segoe UI", 8), anchor="nw",
        justify=tk.LEFT, wraplength=345,
    )
    self.comparison_summary_label.pack(fill=tk.BOTH, expand=True)

  def toggle_comparison_panel(self):
    if self._comparison_collapsed:
      self.comparison_rail.pack_forget()
      self.comparison_panel.pack(side=tk.RIGHT, fill=tk.Y)
      self._comparison_collapsed = False
    else:
      self.comparison_panel.pack_forget()
      self.comparison_rail.pack(side=tk.RIGHT, fill=tk.Y)
      self._comparison_collapsed = True

  def _on_comparison_input_change(self, event):
    if event.widget in (self.source_combo, self.destination_combo, self.traffic_combo):
      self._refresh_comparison()

  @staticmethod
  def _runner_combobox(parent, label, variable, values, width=12):
    tk.Label(
        parent, text=label, bg="#0F172A", fg="#94A3B8",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(8, 3))
    combo = ttk.Combobox(
        parent, textvariable=variable, values=values, width=width,
        state="readonly",
    )
    combo.pack(side=tk.LEFT, padx=(0, 3))
    return combo

  def _seed_initial_graph(self):
    """Populate a starter graph so the user can test immediately."""
    self.create_node("Core", 550, 220, "#EC4899", radius=30)
    self.create_node("Node 1", 340, 440, "#3B82F6")
    self.create_node("Node 2", 550, 500, "#10B981")
    self.create_node("Node 3", 760, 440, "#F59E0B")
    self.node_counter = 4

    self.create_edge("Core", "Node 1", {"weight": 5.0, "distance": "12km"})
    self.create_edge("Core", "Node 2", {"weight": 3.0, "distance": "28km"})
    self.create_edge("Core", "Node 3", {"weight": 7.5, "distance": "8km"})
    self.create_edge("Node 1", "Node 2", {"weight": 2.0, "latency": "4ms"})

  def _node_attributes(self, node_id):
    attributes = dict(self.nodes.get(node_id, {}).get("attributes", {}))
    attributes.update(self._demo_attribute_overrides.get(node_id, {}))
    return attributes

  def load_algo_compare_demo(self):
    specs = {
        "Core": (550, 220, "#EC4899", {
            "battery": 1.0, "criticality": 1.0, "max_children": 8,
            "queue_capacity": 12, "queue_size": 0, "priority": "Critical",
            "traffic_class": "Critical", "role": "gateway",
        }),
        "Node 1": (340, 440, "#3B82F6", {
            "battery": 0.55, "criticality": 0.2, "max_children": 2,
            "queue_capacity": 8, "queue_size": 2, "priority": "Standard",
            "traffic_class": "Standard",
        }),
        "Node 2": (550, 500, "#10B981", {
            "battery": 0.9, "criticality": 0.9, "max_children": 4,
            "queue_capacity": 8, "queue_size": 0, "priority": "Critical",
            "traffic_class": "Standard",
        }),
        "Node 3": (760, 440, "#F59E0B", {
            "battery": 0.7, "criticality": 0.3, "max_children": 3,
            "queue_capacity": 8, "queue_size": 0, "priority": "Standard",
            "traffic_class": "Standard",
        }),
        "Node 4": (260, 330, "#60A5FA", {
            "battery": 0.4, "criticality": 0.1, "max_children": 2,
            "queue_capacity": 8, "queue_size": 5, "priority": "Standard",
            "traffic_class": "Standard",
        }),
        "Node 5": (840, 330, "#34D399", {
            "battery": 0.95, "criticality": 0.95, "max_children": 2,
            "queue_capacity": 8, "queue_size": 0, "priority": "Critical",
            "traffic_class": "Standard",
        }),
        "Node 6": (550, 100, "#FBBF24", {
            "battery": 0.1, "criticality": 0.1, "max_children": 1,
            "queue_capacity": 8, "queue_size": 8, "priority": "Bulk",
            "traffic_class": "Bulk",
        }),
        "Node 7": (550, 570, "#A78BFA", {
            "battery": 0.8, "criticality": 0.2, "max_children": 3,
            "queue_capacity": 2, "queue_size": 1, "priority": "Standard",
            "traffic_class": "Standard",
        }),
    }

    demo_ids = {}
    for label, (x, y, color, attributes) in specs.items():
      node_id = label
      if node_id not in self.nodes:
        self.create_node(node_id, x, y, color, attributes=attributes)
      demo_ids[label] = node_id
      self._demo_attribute_overrides[node_id] = dict(attributes)

    demo_edges = [
        ("Core", "Node 1", {
            "weight": 5.0, "distance": "12km",
        }),
        ("Core", "Node 2", {
            "weight": 3.0, "distance": "28km",
        }),
        ("Core", "Node 3", {
            "weight": 7.5, "distance": "8km",
        }),
        ("Node 1", "Node 2", {
            "weight": 2.0, "latency": "4ms",
        }),
        ("Node 7", "Node 4", {
            "weight": 1.2, "distance": 40, "latency": 0.2, "utilization": 0.05,
        }),
        ("Node 4", "Node 1", {
            "weight": 1.0, "distance": 1, "latency": 0.2, "utilization": 0.05,
        }),
        ("Node 7", "Node 5", {
            "weight": 1.2, "distance": 40, "latency": 5.0, "utilization": 0.8,
        }),
        ("Node 5", "Node 2", {
            "weight": 1.0, "distance": 1, "latency": 5.0, "utilization": 0.8,
        }),
        ("Node 7", "Node 6", {
            "weight": 1.5, "distance": 40, "latency": 8.0, "utilization": 0.9,
        }),
        ("Node 6", "Core", {
            "weight": 20.0, "distance": 15, "latency": 20.0, "utilization": 0.8,
        }),
    ]
    for left, right, params in demo_edges:
      u, v = demo_ids[left], demo_ids[right]
      exists = any({edge.get("u"), edge.get("v")} == {u, v} for edge in self.edges)
      if not exists:
        self.create_edge(u, v, params)

    self.source_var.set(demo_ids["Node 7"])
    self.destination_var.set(demo_ids["Core"])
    self.selected_node_var.set(demo_ids["Node 5"])
    self.traffic_class_var.set("Node Default")
    self._visual_algorithm = None
    self._visual_signature = None
    self._failed_nodes.clear()
    self._failed_links.clear()
    self._active_path = []
    self._visual_reroutes = 0
    self._visual_packet_count = 0
    numbered_nodes = []
    for node_id in self.nodes:
      match = re.fullmatch(r"Node (\d+)", str(node_id))
      if match:
        numbered_nodes.append(int(match.group(1)))
    self.node_counter = max(self.node_counter, max(numbered_nodes, default=0) + 1)
    self._refresh_runner_controls()
    self._ensure_visual_algorithm()
    self._refresh_runner_metrics()
    self.status_var.set(
        "Compare demo loaded: Node 7 → Core; missing topology was appended, existing links were preserved."
    )
    self._refresh_comparison()

  def _refresh_runner_controls(self):
    node_ids = [str(node_id) for node_id in self.nodes]
    for combo in (self.source_combo, self.destination_combo, self.failed_node_combo):
      combo["values"] = node_ids

    if not node_ids:
      self.source_var.set("")
      self.destination_var.set("")
      self.selected_node_var.set("")
      return

    destination = self.destination_var.get()
    if destination not in node_ids:
      destination = "Core" if "Core" in node_ids else node_ids[0]
      self.destination_var.set(destination)

    source = self.source_var.get()
    if source not in node_ids:
      source = next((node_id for node_id in node_ids if node_id != destination), destination)
      self.source_var.set(source)

    selected = self.selected_node_var.get()
    if selected not in node_ids:
      self.selected_node_var.set(source)

  def _resolve_node_id(self, value):
    return next((node_id for node_id in self.nodes if str(node_id) == value), None)

  @staticmethod
  def _clean_edge_params(params):
    cleaned = dict(params) if isinstance(params, dict) else {}
    for key in (
        "weight", "distance", "cost", "latency", "bandwidth", "capacity",
        "utilization", "used_bandwidth",
    ):
      value = cleaned.get(key)
      if not isinstance(value, str):
        continue
      try:
        cleaned[key] = float(value)
      except ValueError:
        match = re.match(r"^\s*[-+]?(?:\d+(?:\.\d*)?|\.\d+)", value)
        if match:
          cleaned[key] = float(match.group(0))
    return cleaned

  def _topology_signature(self, algorithm_name, destination):
    node_signature = tuple(
        (
            repr(node_id),
            tuple(sorted(
                (str(key), repr(value))
                for key, value in self._node_attributes(node_id).items()
            )),
        )
        for node_id in self.nodes
    )
    edge_signature = tuple(
        (
            repr(edge.get("u")),
            repr(edge.get("v")),
            tuple(sorted((str(key), repr(value)) for key, value in edge.get("params", {}).items())),
        )
        for edge in self.edges
    )
    return algorithm_name, destination, node_signature, edge_signature

  @staticmethod
  def _algorithm_specs():
    return (
        ("Algo 1 - CW-BPR", "CW-BPR", Algorithm1, "#38BDF8"),
        ("Algo 2 - HLR", "HLR", Algorithm2, "#A78BFA"),
        ("Algo 3 - PAGD", "PAGD", Algorithm3, "#34D399"),
        ("Algo 4 - ACMRH", "ACMRH", Algorithm4, "#F59E0B"),
    )

  def _build_visual_topology(self, destination):
    topology_nodes = {}
    for node_id in self.nodes:
      attributes = self._node_attributes(node_id)
      battery = attributes.get("battery", attributes.get("energy", 1.0))
      topology_nodes[node_id] = dict(attributes)
      topology_nodes[node_id].update({
          "is_gateway": node_id == destination,
          "battery": battery,
          "initial_battery": attributes.get(
              "initial_battery", attributes.get("initial_energy", battery)
          ),
          "criticality": attributes.get("criticality", 0.1),
          "max_children": attributes.get(
              "max_children", attributes.get("child_capacity", attributes.get("slots"))
          ),
          "queue_capacity": attributes.get(
              "queue_capacity", attributes.get("queue_slots", attributes.get("capacity", 8))
          ),
          "queue_size": attributes.get("queue_size", attributes.get("queue", 0)),
          "load": attributes.get("load", 0.0),
          "priority": attributes.get("priority", "Standard"),
          "traffic_class": attributes.get("traffic_class", "Standard"),
      })
    topology_edges = [
        {
            "u": edge.get("u"),
            "v": edge.get("v"),
            "params": self._clean_edge_params(edge.get("params", {})),
        }
        for edge in self.edges
    ]
    return topology_nodes, topology_edges

  def _ensure_visual_algorithm(self):
    self._refresh_runner_controls()
    source = self._resolve_node_id(self.source_var.get())
    destination = self._resolve_node_id(self.destination_var.get())
    if source is None or destination is None:
      self._visual_algorithm = None
      self._visual_signature = None
      return None, None, None

    algorithm_name = self.algorithm_var.get()
    signature = self._topology_signature(algorithm_name, destination)
    if signature != self._visual_signature:
      algorithm_class = {
          spec[0]: spec[2] for spec in self._algorithm_specs()
      }.get(algorithm_name, Algorithm1)
      topology_nodes, topology_edges = self._build_visual_topology(destination)
      self._visual_algorithm = algorithm_class(
          nodes=topology_nodes,
          edges=topology_edges,
          gateways=[destination],
      )
      self._failed_nodes.intersection_update(self.nodes)
      self._failed_links = {
          link for link in self._failed_links
          if all(node_id in self.nodes for node_id in link)
      }
      for node_id in self._failed_nodes:
        self._visual_algorithm.handle_failure(node=node_id)
      for link in self._failed_links:
        self._visual_algorithm.handle_failure(link=tuple(link))
      self._visual_signature = signature
      self._active_path = []
      self._visual_reroutes = 0
      self._visual_packet_count = 0
      self._draw_visual_state([])
    return self._visual_algorithm, source, destination

  def _draw_visual_state(self, path):
    previous_path = list(self._active_path)
    if previous_path and previous_path != list(path or []):
      self._visual_reroutes += 1
    self._active_path = list(path or [])
    active_links = {
        frozenset((self._active_path[index], self._active_path[index + 1]))
        for index in range(len(self._active_path) - 1)
    }
    previous_links = {
        frozenset((previous_path[index], previous_path[index + 1]))
        for index in range(len(previous_path) - 1)
    }
    rerouted_links = active_links - previous_links if previous_path else set()

    for edge in self.edges:
      link = frozenset((edge.get("u"), edge.get("v")))
      if edge.get("u") in self._failed_nodes or edge.get("v") in self._failed_nodes:
        style = {"fill": "#EF4444", "width": 3, "dash": (3, 3)}
      elif link in rerouted_links:
        style = {"fill": "#F59E0B", "width": 4, "dash": (7, 3)}
      elif link in active_links:
        style = {"fill": "#22D3EE", "width": 4, "dash": ""}
      else:
        style = {
            "fill": self.edge_color,
            "width": self._compute_edge_width(edge.get("params", {})),
            "dash": "",
        }
      self.canvas.itemconfig(edge["line"], **style)

    for node_id, data in self.nodes.items():
      if node_id in self._failed_nodes:
        self.canvas.itemconfig(data["oval"], fill="#B91C1C", outline="#FCA5A5", width=3)
      else:
        self.canvas.itemconfig(
            data["oval"], fill=data["color"], outline="#F8FAFC", width=2
        )
    self._layer_items()

  def _refresh_runner_metrics(self, route=None):
    metrics = self._visual_algorithm.get_metrics() if self._visual_algorithm else {}
    delivery = 100.0 * metrics.get("packet_delivery_ratio", 0.0)
    active_nodes = len(self.nodes) - len(self._failed_nodes)
    self.metrics_label.config(
        text=(
            f"Delivery {delivery:.0f}% | Reroutes {self._visual_reroutes} | "
            f"Active {active_nodes} | Failed {len(self._failed_nodes)}"
        )
    )
    if route:
      route_text = " → ".join(map(str, route))
      self.status_var.set(f"Route: {route_text}")
    elif self.nodes:
      self.status_var.set("No route available for the selected endpoints.")
    else:
      self.status_var.set("Add nodes and links to run a visual test.")

  def _route_latency(self, path):
    latency = 0.0
    for index in range(len(path) - 1):
      pair = {path[index], path[index + 1]}
      edge = next(
          (edge for edge in self.edges if {edge.get("u"), edge.get("v")} == pair),
          None,
      )
      if edge is None:
        continue
      params = self._clean_edge_params(edge.get("params", {}))
      value = params.get("latency", params.get("weight", 1.0))
      try:
        latency += max(0.0, float(value))
      except (TypeError, ValueError):
        latency += 1.0
    return latency

  def _selected_packet(self, source, traffic_class=None):
    source_attributes = self._node_attributes(source) if source in self.nodes else {}
    selected_class = traffic_class or self.traffic_class_var.get()
    if selected_class == "Node Default":
      selected_class = source_attributes.get(
          "traffic_class", source_attributes.get("priority", "Standard")
      )
    selected_class = str(selected_class).strip().title()
    if selected_class not in ("Critical", "Standard", "Bulk"):
      selected_class = "Standard"
    critical = selected_class == "Critical"
    packet = {
        "type": "emergency" if critical else (
            "diagnostic" if selected_class == "Bulk" else "periodic"
        ),
        "traffic_class": selected_class,
        "priority": source_attributes.get("priority", selected_class),
        "critical": critical,
    }
    return packet, selected_class

  @staticmethod
  def _comparison_number(value, default=1.0):
    try:
      result = float(value)
      return result if math.isfinite(result) else default
    except (TypeError, ValueError):
      return default

  def _comparison_edge_metrics(self, edge):
    params = self._clean_edge_params(edge.get("params", {}))
    weight = max(
        0.0,
        self._comparison_number(
            params.get("weight", params.get("cost", params.get("distance", 1.0))),
            1.0,
        ),
    )
    return {
        "latency": max(0.0, self._comparison_number(params.get("latency", weight), weight)),
        "weight": weight,
        "distance": max(0.0, self._comparison_number(params.get("distance", weight), weight)),
    }

  def _comparison_path_metrics(self, path, edges):
    if not path:
      return None
    totals = {"latency": 0.0, "weight": 0.0, "distance": 0.0}
    for index in range(len(path) - 1):
      pair = frozenset((path[index], path[index + 1]))
      edge = next(
          (
              candidate for candidate in edges
              if frozenset((candidate.get("u"), candidate.get("v"))) == pair
          ),
          None,
      )
      if edge is None:
        return None
      for metric, value in self._comparison_edge_metrics(edge).items():
        totals[metric] += value
    return totals

  def _comparison_node_active(self, node_id, nodes):
    data = nodes.get(node_id, {})
    return (
        data.get("alive", data.get("active", True)) is not False
        and str(data.get("status", "up")).lower() not in ("down", "failed", "dead")
        and self._comparison_number(data.get("battery", data.get("energy", 1.0)), 1.0) > 0
    )

  def _shortest_weight_baseline(
      self, nodes, edges, source, destination, failed_nodes, failed_links
  ):
    if (
        source not in nodes
        or destination not in nodes
        or source in failed_nodes
        or destination in failed_nodes
        or not self._comparison_node_active(source, nodes)
        or not self._comparison_node_active(destination, nodes)
    ):
      return None
    adjacency = {}
    for edge in edges:
      left, right = edge.get("u"), edge.get("v")
      if (
          left not in nodes
          or right not in nodes
          or left in failed_nodes
          or right in failed_nodes
          or frozenset((left, right)) in failed_links
          or not self._comparison_node_active(left, nodes)
          or not self._comparison_node_active(right, nodes)
      ):
        continue
      params = edge.get("params", {})
      if (
          params.get("active", params.get("up", True)) is False
          or str(params.get("status", "up")).lower() in ("down", "failed")
      ):
        continue
      capacity = self._comparison_number(
          params.get("bandwidth", params.get("capacity", math.inf)), math.inf
      )
      used = self._comparison_number(
          params.get("used_bandwidth", params.get("utilization", 0.0)), 0.0
      )
      if capacity > 0 and used >= capacity:
        continue
      weight = self._comparison_edge_metrics(edge)["weight"]
      adjacency.setdefault(left, []).append((right, weight))
      adjacency.setdefault(right, []).append((left, weight))

    distances = {source: 0.0}
    previous = {}
    queue = [(0.0, 0, source)]
    sequence = 0
    while queue:
      cost, _, current = heapq.heappop(queue)
      if cost != distances.get(current):
        continue
      if current == destination:
        path = [current]
        while current in previous:
          current = previous[current]
          path.append(current)
        return list(reversed(path))
      for neighbor, edge_weight in adjacency.get(current, ()):
        next_cost = cost + edge_weight
        if next_cost < distances.get(neighbor, math.inf):
          distances[neighbor] = next_cost
          previous[neighbor] = current
          sequence += 1
          heapq.heappush(queue, (next_cost, sequence, neighbor))
    return None

  def _new_comparison_algorithm(
      self, algorithm_class, nodes, edges, destination, failed_nodes, failed_links
  ):
    algorithm = algorithm_class(
        nodes={node_id: dict(data) for node_id, data in nodes.items()},
        edges=[
            {
                "u": edge.get("u"),
                "v": edge.get("v"),
                "params": dict(edge.get("params", {})),
            }
            for edge in edges
        ],
        gateways=[destination],
    )
    for node_id in failed_nodes:
      algorithm.handle_failure(node=node_id)
    for link in failed_links:
      algorithm.handle_failure(link=tuple(link))
    return algorithm

  def _comparison_route(
      self, algorithm_class, nodes, edges, source, destination, packet,
      failed_nodes, failed_links,
  ):
    algorithm = self._new_comparison_algorithm(
        algorithm_class, nodes, edges, destination, failed_nodes, failed_links
    )
    admitted = True
    enqueue = getattr(algorithm, "enqueue_packet", None)
    if callable(enqueue):
      admitted = enqueue(packet, node=source)
      if admitted:
        algorithm.dequeue_packet(source)
    path = algorithm.route(source, packet=packet) if admitted else None
    if not path or path[-1] != destination:
      path = None
    return algorithm, path

  @staticmethod
  def _percent_better(baseline, value):
    if baseline is None or value is None:
      return "N/A"
    if baseline == 0:
      return "0.0%" if value == 0 else "N/A (baseline 0)"
    improvement = (baseline - value) / abs(baseline) * 100.0
    return f"{improvement:+.1f}%"

  def _refresh_comparison(self):
    if (
        self._comparison_refresh_suspended
        or not hasattr(self, "comparison_chart")
    ):
      return
    self._refresh_runner_controls()
    source = self._resolve_node_id(self.source_var.get())
    destination = self._resolve_node_id(self.destination_var.get())
    algorithm_specs = self._algorithm_specs()
    self.comparison_endpoints_label.config(
        text=(
            f"From {source} → {destination} · Traffic {self.traffic_class_var.get()} · "
            f"Failed nodes {len(self._failed_nodes)} / links {len(self._failed_links)}"
            if source is not None and destination is not None
            else "Select valid source and target endpoints to compare routes."
        )
    )
    self._comparison_results = {}
    self._comparison_baseline = None
    if source is None or destination is None:
      self.comparison_percent_label.config(text="No endpoints available for comparison.")
      self.comparison_summary_label.config(text="Add nodes and select source and target.")
      self._draw_comparison_chart()
      return

    topology_nodes, topology_edges = self._build_visual_topology(destination)
    failed_nodes = set(self._failed_nodes)
    failed_links = set(self._failed_links)
    packet, traffic_class = self._selected_packet(source)
    baseline_path = self._shortest_weight_baseline(
        topology_nodes, topology_edges, source, destination, failed_nodes, failed_links
    )
    self._comparison_baseline = self._comparison_path_metrics(
        baseline_path, topology_edges
    )

    comparison_errors = []
    for name, short_name, algorithm_class, color in algorithm_specs:
      try:
        _, baseline_algorithm_path = self._comparison_route(
            algorithm_class, topology_nodes, topology_edges, source, destination,
            packet, set(), set(),
        )
        algorithm, path = self._comparison_route(
            algorithm_class, topology_nodes, topology_edges, source, destination,
            packet, failed_nodes, failed_links,
        )
        delivered = path is not None
        path_metrics = self._comparison_path_metrics(path, topology_edges)
        hops = max(0, len(path) - 1) if path else 0
        algorithm.record_packet_result(
            delivered,
            critical=traffic_class == "Critical",
            latency=path_metrics["latency"] if path_metrics else 0.0,
            hops=hops,
            battery_consumed=0.01 * hops,
        )
        algorithm_metrics = algorithm.get_metrics()

        critical_packet, _ = self._selected_packet(source, "Critical")
        _, critical_path = self._comparison_route(
            algorithm_class, topology_nodes, topology_edges, source, destination,
            critical_packet, failed_nodes, failed_links,
        )
        reroutes = None
        if path is not None:
          reroutes = max(
              0,
              int(self._comparison_number(algorithm_metrics.get("reroutes", 0), 0)),
          )
          if baseline_algorithm_path is not None and baseline_algorithm_path != path:
            reroutes += 1
        self._comparison_results[short_name] = {
            "name": name,
            "color": color,
            "path": path,
            "latency": path_metrics["latency"] if path_metrics else None,
            "weight": path_metrics["weight"] if path_metrics else None,
            "distance": path_metrics["distance"] if path_metrics else None,
            "delivery": 100.0 if delivered else 0.0,
            "critical_survival": 100.0 if critical_path else 0.0,
            "critical_path": critical_path,
            "reroutes": reroutes,
            "battery": 0.01 * hops if path else None,
            "drops_bulk": algorithm_metrics.get("dropped_bulk", 0),
        }
      except (KeyError, TypeError, ValueError, IndexError, RuntimeError, ZeroDivisionError, OverflowError) as error:
        comparison_errors.append(f"{short_name}: {error}")
        self._comparison_results[short_name] = {
            "name": name, "color": color, "path": None,
            "latency": None, "weight": None, "distance": None,
            "delivery": None, "critical_survival": None,
            "critical_path": None, "reroutes": None, "battery": None,
            "error": str(error),
        }

    self._draw_comparison_chart()
    self.comparison_percent_label.config(
        text=self._comparison_percent_text()
    )
    summary = self._comparison_summary_text(traffic_class)
    if comparison_errors:
      summary += "\nEvaluation issue: " + "; ".join(comparison_errors)
    self.comparison_summary_label.config(text=summary)

  def _comparison_percent_text(self):
    if self._comparison_baseline is None:
      return "No reachable weight-shortest baseline."
    lines = []
    for metric, label in (
        ("latency", "Latency"),
        ("weight", "Weight"),
        ("distance", "Distance"),
    ):
      values = [
          f"{short_name} {self._percent_better(self._comparison_baseline.get(metric), row.get(metric))}"
          for short_name, row in self._comparison_results.items()
      ]
      lines.append(f"{label}: " + " · ".join(values))
    return "\n".join(lines)

  def _best_comparison_names(
      self, metric, highest=False, require_route=True, route_key="path"
  ):
    candidates = [
        (short_name, row.get(metric))
        for short_name, row in self._comparison_results.items()
        if row.get(metric) is not None and (not require_route or row.get(route_key))
    ]
    if not candidates:
      return "N/A"
    best_value = (
        max(value for _, value in candidates)
        if highest else min(value for _, value in candidates)
    )
    winners = [
        name for name, value in candidates
        if math.isclose(value, best_value, rel_tol=1e-9, abs_tol=1e-9)
    ]
    return ", ".join(winners)

  def _comparison_summary_text(self, traffic_class):
    reachable = any(row.get("path") for row in self._comparison_results.values())
    if not reachable:
      return "No algorithm found a route on the active topology."
    lines = [
        f"Lowest latency: {self._best_comparison_names('latency')}",
        f"Lowest edge weight: {self._best_comparison_names('weight')}",
        f"Shortest distance: {self._best_comparison_names('distance')}",
        f"Highest delivery: {self._best_comparison_names('delivery')} (single-step)",
        f"Critical survival: {self._best_comparison_names('critical_survival', route_key='critical_path')} (probe)",
        f"Fewest reroutes: {self._best_comparison_names('reroutes')}",
        f"Lowest estimated battery: {self._best_comparison_names('battery')}",
        f"Traffic evaluated: {traffic_class}",
    ]
    if traffic_class == "Bulk":
      lines.append(
          "Bulk drops (PAGD / ACMRH): "
          f"{self._comparison_results.get('PAGD', {}).get('drops_bulk', 0)} / "
          f"{self._comparison_results.get('ACMRH', {}).get('drops_bulk', 0)}"
      )
    return "\n".join(lines)

  def _draw_comparison_chart(self, event=None):
    if not hasattr(self, "comparison_chart"):
      return
    chart = self.comparison_chart
    chart.delete("all")
    width = max(300, event.width if event is not None else chart.winfo_width())
    left = 64
    value_width = 62
    bar_width = max(80, width - left - value_width - 12)
    groups = (
        ("Latency", "latency"),
        ("Edge weight", "weight"),
        ("Distance", "distance"),
    )
    sources = [("Base", self._comparison_baseline, "#64748B")]
    sources.extend(
        (short_name, row, row["color"])
        for short_name, row in self._comparison_results.items()
    )
    y = 8
    for label, metric in groups:
      chart.create_text(
          7, y, text=label, fill="#CBD5E1", anchor="nw",
          font=("Segoe UI", 9, "bold"),
      )
      y += 17
      values = [
          row.get(metric) if row is not None else None
          for _, row, _ in sources
      ]
      max_value = max((value for value in values if value is not None), default=0.0)
      scale = max_value if max_value > 0 else 1.0
      for (name, _, color), value in zip(sources, values):
        chart.create_text(
            7, y, text=name, fill="#94A3B8", anchor="nw",
            font=("Segoe UI", 7),
        )
        if value is not None:
          draw_width = max(2, bar_width * max(0.0, value) / scale)
          chart.create_rectangle(
              left, y + 2, left + draw_width, y + 12,
              fill=color, outline="",
          )
          value_text = f"{value:.2f}"
        else:
          value_text = "N/A"
        chart.create_text(
            width - 5, y, text=value_text, fill="#CBD5E1", anchor="ne",
            font=("Consolas", 7),
        )
        y += 18
      y += 7

  def run_visual_step(self):
    try:
      algorithm, source, destination = self._ensure_visual_algorithm()
      if algorithm is None:
        self._refresh_runner_metrics()
        return

      self._visual_packet_count += 1
      packet, traffic_class = self._selected_packet(source)
      critical = traffic_class == "Critical"
      admitted = True
      if isinstance(algorithm, (Algorithm3, Algorithm4)):
        admitted = algorithm.enqueue_packet(packet, node=source)
        if admitted:
          algorithm.dequeue_packet(source)

      route = algorithm.route(source, packet=packet) if admitted else None
      delivered = bool(route and route[-1] == destination)
      algorithm.record_packet_result(
          delivered,
          critical=critical,
          latency=self._route_latency(route) if delivered else 0.0,
          hops=max(0, len(route) - 1) if delivered else 0,
          battery_consumed=0.01 * max(0, len(route) - 1) if delivered else 0.0,
      )
      self._draw_visual_state(route)
      self._refresh_runner_metrics(route)
      self._refresh_comparison()
    except (KeyError, TypeError, ValueError, IndexError, RuntimeError, tk.TclError) as error:
      self.status_var.set(f"Visual test error: {error}")
      self._refresh_comparison()

  def _fail_node(self, node_id):
    if node_id is None:
      self.status_var.set("Select a node before injecting a failure.")
      return
    if node_id in self._failed_nodes:
      self.status_var.set(f"{node_id} is already failed.")
      return
    algorithm, source, _ = self._ensure_visual_algorithm()
    if algorithm is None:
      self.status_var.set("Add nodes and select a valid route first.")
      return
    self._failed_nodes.add(node_id)
    algorithm.handle_failure(node=node_id)
    try:
      route = algorithm.route(source)
      self._draw_visual_state(route)
      self._refresh_runner_metrics(route)
      self.status_var.set(
          f"Failed node {node_id}; " +
          (f"rerouted via {' → '.join(map(str, route))}" if route else "no route remains.")
      )
      self._refresh_comparison()
    except (KeyError, TypeError, ValueError, IndexError, RuntimeError, tk.TclError) as error:
      self.status_var.set(f"Failure recovery error: {error}")
      self._draw_visual_state(None)
      self._refresh_runner_metrics()
      self._refresh_comparison()

  def fail_selected_node(self):
    self._fail_node(self._resolve_node_id(self.selected_node_var.get()))

  def fail_random_node(self):
    candidates = [node_id for node_id in self.nodes if node_id not in self._failed_nodes]
    if not candidates:
      self.status_var.set("There are no active nodes to fail.")
      return
    self._fail_node(random.choice(candidates))

  def reset_visual_test(self):
    self._failed_nodes.clear()
    self._failed_links.clear()
    self._active_path = []
    self._visual_reroutes = 0
    self._visual_packet_count = 0
    self._visual_algorithm = None
    self._visual_signature = None
    self._draw_visual_state([])
    self._ensure_visual_algorithm()
    self._refresh_runner_metrics()
    self.status_var.set("Visual test reset; canvas topology is unchanged.")
    self._refresh_comparison()

  # ==========================================
  # Node & Edge Creation
  # ==========================================
  def add_node_prompt(self):
    """Triggered by the '+ Add New Node' button."""
    default_name = f"Node {self.node_counter}"
    name = simpledialog.askstring(
        "New Node",
        "Enter node label:",
        initialvalue=default_name,
        parent=self.root,
    )
    if not name:
      return
    if name in self.nodes:
      name = f"{name}_{self.node_counter}"

    color_code = colorchooser.askcolor(
        title="Choose Node Color", initialcolor="#38BDF8", parent=self.root
    )[1]
    if not color_code:
      color_code = "#38BDF8"

    # Place slightly offset near center so stacked additions remain visible
    offset = (self.node_counter * 25) % 180 - 90
    x = 550 + offset
    y = 350 + offset
    self.create_node(name, x, y, color_code)
    self.node_counter += 1
    self._refresh_comparison()

  def create_node(self, node_id, x, y, color="#38BDF8", radius=26, attributes=None):
    oval = self.canvas.create_oval(
        x - radius,
        y - radius,
        x + radius,
        y + radius,
        fill=color,
        outline="#F8FAFC",
        width=2,
        tags=("node", node_id),
    )
    text = self.canvas.create_text(
        x,
        y,
        text=node_id,
        fill="#FFFFFF",
        font=("Segoe UI", 10, "bold"),
        tags=("node_text", node_id),
    )
    self.nodes[node_id] = {
        "x": x,
        "y": y,
        "color": color,
        "radius": radius,
        "oval": oval,
        "text": text,
        "attributes": dict(attributes or {}),
    }
    self._layer_items()
    self._refresh_runner_controls()

  def create_edge(self, u, v, params=None):
    if u == v:
      return
    # Avoid duplicate edge between the same pair; instead open editor
    for edge in self.edges:
      if {edge["u"], edge["v"]} == {u, v}:
        self.edit_edge_dialog(edge)
        return

    if params is None:
      params = {"weight": 1.0}

    x1, y1 = self.nodes[u]["x"], self.nodes[u]["y"]
    x2, y2 = self.nodes[v]["x"], self.nodes[v]["y"]
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2

    width = self._compute_edge_width(params)
    line = self.canvas.create_line(
        x1,
        y1,
        x2,
        y2,
        fill=self.edge_color,
        width=width,
        activefill="#94A3B8",
        tags=("edge",),
    )

    label_str = self._format_params(params)
    text = self.canvas.create_text(
        mx,
        my,
        text=label_str,
        fill="#E2E8F0",
        font=("Segoe UI", 8, "bold"),
        tags=("edge_label",),
    )
    bbox = self.canvas.bbox(text)
    pill = self.canvas.create_rectangle(
        bbox[0] - 6,
        bbox[1] - 3,
        bbox[2] + 6,
        bbox[3] + 3,
        fill=self.pill_bg,
        outline=self.pill_border,
        width=1,
        tags=("edge_pill",),
    )

    edge_obj = {
        "u": u,
        "v": v,
        "params": params,
        "line": line,
        "pill": pill,
        "text": text,
    }
    self.edges.append(edge_obj)
    self._layer_items()
    self._refresh_runner_controls()

  # ==========================================
  # Hit Detection & Geometry Helpers
  # ==========================================
  def _get_node_at(self, x, y):
    for node_id, data in reversed(list(self.nodes.items())):
      if math.hypot(x - data["x"], y - data["y"]) <= data["radius"] + 3:
        return node_id
    return None

  def _get_edge_at(self, x, y):
    # First check pill bounding boxes
    for edge in self.edges:
      bbox = self.canvas.bbox(edge["pill"])
      if bbox and bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]:
        return edge

    # Next check proximity to line segments
    for edge in self.edges:
      x1, y1 = self.nodes[edge["u"]]["x"], self.nodes[edge["u"]]["y"]
      x2, y2 = self.nodes[edge["v"]]["x"], self.nodes[edge["v"]]["y"]
      if self._point_to_segment_dist(x, y, x1, y1, x2, y2) <= 8.0:
        return edge
    return None

  @staticmethod
  def _point_to_segment_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
      return math.hypot(px - x1, py - y1)
    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)

  @staticmethod
  def _format_params(params):
    return "\n".join(f"{k}: {v}" for k, v in params.items())

  @staticmethod
  def _compute_edge_width(params):
    try:
      w = float(params.get("weight", 1.0))
      return max(1.5, min(w * 0.65, 7.0))
    except (ValueError, TypeError):
      return 2.0

  def _update_connected_edges(self, node_id):
    for edge in self.edges:
      if edge["u"] == node_id or edge["v"] == node_id:
        x1, y1 = self.nodes[edge["u"]]["x"], self.nodes[edge["u"]]["y"]
        x2, y2 = self.nodes[edge["v"]]["x"], self.nodes[edge["v"]]["y"]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2

        self.canvas.coords(edge["line"], x1, y1, x2, y2)
        self.canvas.coords(edge["text"], mx, my)
        bbox = self.canvas.bbox(edge["text"])
        self.canvas.coords(
            edge["pill"], bbox[0] - 6, bbox[1] - 3, bbox[2] + 6, bbox[3] + 3
        )

  def _layer_items(self):
    """Ensure edges sit behind pills, which sit behind nodes."""
    self.canvas.tag_lower("edge")
    self.canvas.tag_raise("edge_pill")
    self.canvas.tag_raise("edge_label")
    self.canvas.tag_raise("node")
    self.canvas.tag_raise("node_text")

  # ==========================================
  # Mouse Event Handlers
  # ==========================================
  def on_left_press(self, event):
    self.drag_moved = False
    node_id = self._get_node_at(event.x, event.y)

    # Support Shift + Left-Drag as an alternative to Right-Drag for connecting nodes
    if node_id and (event.state & 0x0001):
      self.connect_start_id = node_id
      nx_pos, ny_pos = self.nodes[node_id]["x"], self.nodes[node_id]["y"]
      self.temp_line = self.canvas.create_line(
          nx_pos,
          ny_pos,
          event.x,
          event.y,
          fill="#38BDF8",
          width=2.5,
          dash=(5, 3),
      )
      return

    if node_id:
      self.drag_node_id = node_id

  def on_left_drag(self, event):
    if self.connect_start_id and self.temp_line:
      nx_pos = self.nodes[self.connect_start_id]["x"]
      ny_pos = self.nodes[self.connect_start_id]["y"]
      self.canvas.coords(self.temp_line, nx_pos, ny_pos, event.x, event.y)
      return

    if self.drag_node_id:
      self.drag_moved = True
      node = self.nodes[self.drag_node_id]
      r = node["radius"]
      node["x"], node["y"] = event.x, event.y
      self.canvas.coords(
          node["oval"], event.x - r, event.y - r, event.x + r, event.y + r
      )
      self.canvas.coords(node["text"], event.x, event.y)
      self._update_connected_edges(self.drag_node_id)

  def on_left_release(self, event):
    # Finish Shift+Drag connection if active
    if self.connect_start_id:
      self._finish_connection(event.x, event.y)
      return

    if self.drag_node_id:
      clicked_node = self.drag_node_id
      self.drag_node_id = None
      # If the user clicked without dragging, open color picker for that node
      if not self.drag_moved:
        self.change_node_color(clicked_node)
      return

    # Check if user clicked on an edge or its weight pill
    clicked_edge = self._get_edge_at(event.x, event.y)
    if clicked_edge:
      self.edit_edge_dialog(clicked_edge)

  # Right-click drag-to-connect handlers
  def on_connect_press(self, event):
    node_id = self._get_node_at(event.x, event.y)
    if node_id:
      self.connect_start_id = node_id
      nx_pos, ny_pos = self.nodes[node_id]["x"], self.nodes[node_id]["y"]
      self.temp_line = self.canvas.create_line(
          nx_pos,
          ny_pos,
          event.x,
          event.y,
          fill="#38BDF8",
          width=2.5,
          dash=(5, 3),
      )

  def on_connect_drag(self, event):
    if self.connect_start_id and self.temp_line:
      nx_pos = self.nodes[self.connect_start_id]["x"]
      ny_pos = self.nodes[self.connect_start_id]["y"]
      self.canvas.coords(self.temp_line, nx_pos, ny_pos, event.x, event.y)

  def on_connect_release(self, event):
    if self.connect_start_id:
      self._finish_connection(event.x, event.y)

  def _finish_connection(self, x, y):
    if self.temp_line:
      self.canvas.delete(self.temp_line)
      self.temp_line = None

    target_id = self._get_node_at(x, y)
    source_id = self.connect_start_id
    self.connect_start_id = None

    if target_id and target_id != source_id:
      weight = simpledialog.askfloat(
          "New Connection",
          f"Enter initial weight between '{source_id}' and '{target_id}':",
          initialvalue=1.0,
          parent=self.root,
      )
      if weight is not None:
        self.create_edge(source_id, target_id, {"weight": weight})
        self._refresh_comparison()

  # ==========================================
  # Interactive Editing Dialogs
  # ==========================================
  def change_node_color(self, node_id):
    current_color = self.nodes[node_id]["color"]
    new_color = colorchooser.askcolor(
        title=f"Change Color for {node_id}",
        initialcolor=current_color,
        parent=self.root,
    )[1]
    if new_color:
      self.nodes[node_id]["color"] = new_color
      self.canvas.itemconfig(self.nodes[node_id]["oval"], fill=new_color)

  def edit_edge_dialog(self, edge):
    """Modal window to edit weight, distance, or add/remove custom parameters."""
    dialog = tk.Toplevel(self.root)
    dialog.title(f"Edit Edge: {edge['u']} ↔ {edge['v']}")
    dialog.configure(bg="#111827")
    dialog.geometry("360x340")
    dialog.transient(self.root)
    dialog.grab_set()

    tk.Label(
        dialog,
        text=f"Parameters ({edge['u']} ↔ {edge['v']})",
        bg="#111827",
        fg="#F8FAFC",
        font=("Segoe UI", 11, "bold"),
    ).pack(pady=(12, 6))

    tk.Label(
        dialog,
        text="Format: key=value (one per line)",
        bg="#111827",
        fg="#94A3B8",
        font=("Segoe UI", 9),
    ).pack(pady=(0, 8))

    text_box = tk.Text(
        dialog,
        height=9,
        width=38,
        bg="#1E293B",
        fg="#F8FAFC",
        insertbackground="#FFFFFF",
        font=("Consolas", 10),
        relief=tk.FLAT,
        padx=8,
        pady=8,
    )
    text_box.pack(padx=16, pady=4)

    # Pre-fill with current edge parameters
    current_lines = "\n".join(f"{k}={v}" for k, v in edge["params"].items())
    text_box.insert("1.0", current_lines)

    def save_changes():
      raw = text_box.get("1.0", tk.END).strip()
      new_params = {}
      for line in raw.splitlines():
        if "=" in line:
          k, v = line.split("=", 1)
          k, v = k.strip(), v.strip()
          if k:
            # Convert numeric strings to float/int if possible
            try:
              v_parsed = float(v)
              if v_parsed.is_integer():
                v_parsed = int(v_parsed)
              new_params[k] = v_parsed
            except ValueError:
              new_params[k] = v
      if not new_params:
        new_params = {"weight": 1.0}

      edge["params"] = new_params
      self.canvas.itemconfig(
          edge["text"], text=self._format_params(new_params)
      )
      self.canvas.itemconfig(
          edge["line"], width=self._compute_edge_width(new_params)
      )
      self._update_connected_edges(edge["u"])
      self._refresh_runner_controls()
      dialog.destroy()
      self._refresh_comparison()

    def delete_edge():
      self.canvas.delete(edge["line"])
      self.canvas.delete(edge["pill"])
      self.canvas.delete(edge["text"])
      self.edges.remove(edge)
      self._refresh_runner_controls()
      dialog.destroy()
      self._refresh_comparison()

    btn_frame = tk.Frame(dialog, bg="#111827")
    btn_frame.pack(pady=14)

    tk.Button(
        btn_frame,
        text="Save Changes",
        command=save_changes,
        bg="#10B981",
        fg="#FFFFFF",
        font=("Segoe UI", 9, "bold"),
        relief=tk.FLAT,
        padx=12,
        pady=5,
        cursor="hand2",
    ).pack(side=tk.LEFT, padx=6)

    tk.Button(
        btn_frame,
        text="Delete Edge",
        command=delete_edge,
        bg="#EF4444",
        fg="#FFFFFF",
        font=("Segoe UI", 9, "bold"),
        relief=tk.FLAT,
        padx=12,
        pady=5,
        cursor="hand2",
    ).pack(side=tk.LEFT, padx=6)

  def clear_canvas(self):
    self.canvas.delete("all")
    self.nodes.clear()
    self.edges.clear()
    self._demo_attribute_overrides.clear()
    self.node_counter = 1
    self.reset_visual_test()


if __name__ == "__main__":
  root = tk.Tk()
  app = InteractiveNetworkGraph(root)
  root.mainloop()