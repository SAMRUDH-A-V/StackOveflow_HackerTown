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
from custom_algo2 import Algorithm as DAPRAlgorithm

HeartbeatReachabilityAlgorithm = DAPRAlgorithm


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
    self._heartbeat_elapsed = 0.0
    self._heartbeat_energy_per_packet = 0.01
    self._heartbeat_next_due = {}
    self._heartbeat_stats = {}
    self._heartbeat_pulse_phase = 0.0
    self._heartbeat_canvas_positions = {}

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
    self.notebook = ttk.Notebook(self.root)
    self.notebook.pack(fill=tk.BOTH, expand=True)
    self.default_tab = tk.Frame(self.notebook, bg=self.bg_color)
    self.heartbeat_tab = tk.Frame(self.notebook, bg=self.bg_color)
    self.notebook.add(self.default_tab, text="Network")
    self.notebook.add(self.heartbeat_tab, text="Heartbeat")

    # Top Control Toolbar
    toolbar = tk.Frame(self.default_tab, bg=self.toolbar_color, height=55, pady=8)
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
        text="Preset 1",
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

    tk.Button(
        toolbar,
        text="Preset 2",
        command=self.load_dapr_failure_preset,
        bg="#B45309",
        fg="#FFFFFF",
        activebackground="#92400E",
        activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"),
        relief=tk.FLAT,
        padx=10,
        pady=6,
        cursor="hand2",
    ).pack(side=tk.LEFT, padx=5)

    tk.Button(
        toolbar,
        text="Preset 3",
        command=self.load_traffic_comparison_preset,
        bg="#7C3AED",
        fg="#FFFFFF",
        activebackground="#6D28D9",
        activeforeground="#FFFFFF",
        font=("Segoe UI", 9, "bold"),
        relief=tk.FLAT,
        padx=10,
        pady=6,
        cursor="hand2",
    ).pack(side=tk.LEFT, padx=5)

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

    runner = tk.Frame(self.default_tab, bg="#0F172A", pady=5)
    runner.pack(side=tk.TOP, fill=tk.X)

    self.algorithm_var = tk.StringVar(value="Algo 1 - CW-BPR")
    self.source_var = tk.StringVar()
    self.destination_var = tk.StringVar()
    self.selected_node_var = tk.StringVar()
    self.traffic_class_var = tk.StringVar(value="Node Default")

    self._runner_combobox(runner, "Algorithm", self.algorithm_var, (
        "Algo 1 - CW-BPR", "Algo 2 - HLR", "Algo 3 - PAGD", "Algo 4 - ACMRH",
        "Algo 5 - DAPR",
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
    status_bar = tk.Frame(self.default_tab, bg="#111827", padx=12, pady=4)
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
    content = tk.Frame(self.default_tab, bg=self.bg_color)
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
    self._build_heartbeat_tab()

  def _build_heartbeat_tab(self):
    self.heartbeat_source_var = tk.StringVar()
    self.heartbeat_target_var = tk.StringVar()
    self.heartbeat_node_var = tk.StringVar()
    self.heartbeat_inspect_all_var = tk.BooleanVar(value=False)
    self.heartbeat_battery_var = tk.DoubleVar(value=100.0)
    self.heartbeat_priority_var = tk.StringVar(value="Standard")
    self.heartbeat_range_var = tk.StringVar(value="320")
    self.heartbeat_tick_var = tk.StringVar(value="1.0")

    controls = tk.Frame(self.heartbeat_tab, bg="#0F172A", padx=12, pady=10)
    controls.pack(fill=tk.X)
    endpoints = tk.Frame(controls, bg="#0F172A")
    endpoints.pack(fill=tk.X, pady=(0, 7))
    tk.Label(
        endpoints, text="Source", bg="#0F172A", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    self.heartbeat_source_combo = ttk.Combobox(
        endpoints, textvariable=self.heartbeat_source_var, width=16,
        state="readonly",
    )
    self.heartbeat_source_combo.pack(side=tk.LEFT, padx=(0, 14))
    tk.Label(
        endpoints, text="Target", bg="#0F172A", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    self.heartbeat_target_combo = ttk.Combobox(
        endpoints, textvariable=self.heartbeat_target_var, width=16,
        state="readonly",
    )
    self.heartbeat_target_combo.pack(side=tk.LEFT, padx=(0, 14))
    ttk.Checkbutton(
        endpoints, text="Inspect all nodes",
        variable=self.heartbeat_inspect_all_var,
        command=self._refresh_heartbeat_table,
    ).pack(side=tk.LEFT)

    options = tk.Frame(controls, bg="#0F172A")
    options.pack(fill=tk.X, pady=(0, 8))
    tk.Label(
        options, text="Radio range (canvas units)", bg="#0F172A", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    tk.Spinbox(
        options, from_=40, to=2000, increment=10,
        textvariable=self.heartbeat_range_var, width=8,
    ).pack(side=tk.LEFT, padx=(0, 16))
    tk.Label(
        options, text="Tick (seconds)", bg="#0F172A", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    tk.Spinbox(
        options, from_=0.1, to=10.0, increment=0.5,
        textvariable=self.heartbeat_tick_var, width=7,
    ).pack(side=tk.LEFT)

    actions = tk.Frame(controls, bg="#0F172A")
    actions.pack(fill=tk.X, pady=(0, 9))
    tk.Button(
        actions, text="Test Reachability", command=self.test_heartbeat_reachability,
        bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8",
        relief=tk.FLAT, padx=10, pady=5, cursor="hand2",
    ).pack(side=tk.LEFT, padx=(0, 6))
    tk.Button(
        actions, text="Step Tick", command=self.step_heartbeat_tick,
        bg="#0F766E", fg="#FFFFFF", activebackground="#115E59",
        relief=tk.FLAT, padx=10, pady=5, cursor="hand2",
    ).pack(side=tk.LEFT, padx=6)
    tk.Button(
        actions, text="Simulate 10 Ticks", command=self.simulate_heartbeat_ticks,
        bg="#0F766E", fg="#FFFFFF", activebackground="#115E59",
        relief=tk.FLAT, padx=10, pady=5, cursor="hand2",
    ).pack(side=tk.LEFT, padx=6)
    tk.Label(
        actions, text="Node", bg="#0F172A", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(18, 5))
    self.heartbeat_node_combo = ttk.Combobox(
        actions, textvariable=self.heartbeat_node_var, width=14,
        state="readonly",
    )
    self.heartbeat_node_combo.pack(side=tk.LEFT, padx=(0, 6))
    tk.Button(
        actions, text="Fail Node", command=lambda: self.set_heartbeat_node_failed(True),
        bg="#B91C1C", fg="#FFFFFF", activebackground="#991B1B",
        relief=tk.FLAT, padx=8, pady=5, cursor="hand2",
    ).pack(side=tk.LEFT, padx=3)
    tk.Button(
        actions, text="Restore Node", command=lambda: self.set_heartbeat_node_failed(False),
        bg="#15803D", fg="#FFFFFF", activebackground="#166534",
        relief=tk.FLAT, padx=8, pady=5, cursor="hand2",
    ).pack(side=tk.LEFT, padx=3)

    editor = tk.LabelFrame(
        self.heartbeat_tab, text="Battery and priority",
        bg="#111827", fg="#E2E8F0", padx=10, pady=7,
        font=("Segoe UI", 9, "bold"),
    )
    editor.pack(fill=tk.X, padx=12, pady=(0, 9))
    tk.Label(
        editor, text="Battery", bg="#111827", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    tk.Scale(
        editor, from_=0, to=100, resolution=1, orient=tk.HORIZONTAL,
        variable=self.heartbeat_battery_var, length=150,
        bg="#111827", fg="#E2E8F0", troughcolor="#334155",
        highlightthickness=0, showvalue=True,
    ).pack(side=tk.LEFT, padx=(0, 12))
    tk.Label(
        editor, text="Priority", bg="#111827", fg="#CBD5E1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(0, 5))
    self.heartbeat_priority_combo = ttk.Combobox(
        editor, textvariable=self.heartbeat_priority_var,
        values=("Critical", "High", "Standard", "Low", "Bulk"),
        width=10, state="readonly",
    )
    self.heartbeat_priority_combo.pack(side=tk.LEFT, padx=(0, 10))
    tk.Button(
        editor, text="Apply", command=self.apply_heartbeat_node_settings,
        bg="#475569", fg="#FFFFFF", activebackground="#334155",
        relief=tk.FLAT, padx=10, pady=4, cursor="hand2",
    ).pack(side=tk.LEFT)
    preset_style = {
        "bg": "#0F766E",
        "fg": "#FFFFFF",
        "activebackground": "#115E59",
        "activeforeground": "#FFFFFF",
        "font": ("Segoe UI", 8, "bold"),
        "relief": tk.FLAT,
        "padx": 5,
        "pady": 4,
        "cursor": "hand2",
    }
    tk.Button(
        editor, text="Preset 1\nHealthy High-Power",
        command=self.apply_heartbeat_preset_healthy,
        **preset_style,
    ).pack(side=tk.LEFT, padx=(8, 3))
    tk.Button(
        editor, text="Preset 2\nLow-Battery Power Save",
        command=self.apply_heartbeat_preset_power_save,
        **preset_style,
    ).pack(side=tk.LEFT, padx=3)
    tk.Button(
        editor, text="Preset 3\nFailure & Reconnect",
        command=self.apply_heartbeat_preset_failure,
        **preset_style,
    ).pack(side=tk.LEFT, padx=3)

    self.heartbeat_status_var = tk.StringVar(
        value="Choose endpoints and test heartbeat reachability."
    )
    self.heartbeat_metrics_var = tk.StringVar(value="")
    info_bar = tk.Frame(self.heartbeat_tab, bg="#111827", padx=12, pady=4)
    info_bar.pack(fill=tk.X)
    tk.Label(
        info_bar, textvariable=self.heartbeat_status_var,
        bg="#111827", fg="#E2E8F0", font=("Segoe UI", 9, "bold"),
        anchor="w",
    ).pack(side=tk.LEFT, fill=tk.X, expand=True)
    tk.Label(
        info_bar, textvariable=self.heartbeat_metrics_var,
        bg="#111827", fg="#94A3B8", font=("Segoe UI", 8), anchor="e",
    ).pack(side=tk.RIGHT, padx=(8, 0))

    heartbeat_body = tk.Frame(self.heartbeat_tab, bg="#0B0F19")
    heartbeat_body.pack(fill=tk.BOTH, expand=True)
    heartbeat_body.grid_columnconfigure(0, weight=1)
    heartbeat_body.grid_rowconfigure(0, weight=1)
    graph_frame = tk.LabelFrame(
        heartbeat_body, text="Live heartbeat mesh",
        bg="#111827", fg="#E2E8F0", padx=8, pady=6,
        font=("Segoe UI", 9, "bold"),
    )
    graph_frame.grid(row=0, column=0, sticky="nsew", padx=12, pady=(0, 4))
    graph_content = tk.Frame(graph_frame, bg="#111827")
    graph_content.pack(fill=tk.BOTH, expand=True)
    self.heartbeat_graph_canvas = tk.Canvas(
        graph_content, height=235, bg=self.bg_color, highlightthickness=0,
    )
    self.heartbeat_graph_canvas.pack(fill=tk.BOTH, expand=True)
    self.heartbeat_graph_canvas.bind(
        "<Configure>", self._refresh_heartbeat_graph
    )

    table_frame = tk.Frame(
        heartbeat_body, bg="#0B0F19", padx=12, pady=4, height=138
    )
    table_frame.grid(row=1, column=0, sticky="ew")
    table_frame.grid_propagate(False)
    columns = ("node", "battery", "priority", "interval", "status", "sent", "used", "saved")
    self.heartbeat_table = ttk.Treeview(
        table_frame, columns=columns, show="headings", height=5
    )
    headings = {
        "node": ("Node", 130),
        "battery": ("Battery", 90),
        "priority": ("Priority", 100),
        "interval": ("Interval", 100),
        "status": ("Heartbeat status", 300),
        "sent": ("TX / OK", 90),
        "used": ("Used", 90),
        "saved": ("Saved", 90),
    }
    for column, (heading, width) in headings.items():
      self.heartbeat_table.heading(column, text=heading)
      self.heartbeat_table.column(column, width=width, minwidth=65, anchor=tk.W)
    self.heartbeat_table.tag_configure("failed", foreground="#FCA5A5")
    self.heartbeat_table.tag_configure("reachable", foreground="#86EFAC")
    self.heartbeat_table.pack(side=tk.LEFT, fill=tk.X, expand=True)
    scrollbar = ttk.Scrollbar(
        table_frame, orient=tk.VERTICAL, command=self.heartbeat_table.yview
    )
    self.heartbeat_table.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    self.heartbeat_source_combo.bind(
        "<<ComboboxSelected>>", self._heartbeat_selection_changed
    )
    self.heartbeat_target_combo.bind(
        "<<ComboboxSelected>>", self._heartbeat_selection_changed
    )
    self.heartbeat_node_combo.bind(
        "<<ComboboxSelected>>", self._load_heartbeat_node_settings
    )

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
        self.comparison_panel, height=420, bg="#0B1220",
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
    self._invalidate_heartbeat_status("Demo topology loaded")
    self._refresh_comparison()
    self._refresh_heartbeat_table()

  def load_dapr_failure_preset(self):
    self.algorithm_var.set("Algo 5 - DAPR")
    self.load_algo_compare_demo()
    self._configure_critical_comparison_topology()
    self.selected_node_var.set("Node 4")
    self._visual_algorithm = None
    self._visual_signature = None
    self.run_visual_step()

    failed_node = "Node 4"
    algorithm = self._ensure_visual_algorithm()[0]
    if algorithm is None or failed_node not in self.nodes:
      self.status_var.set("Preset 2 could not initialize its DAPR failure topology.")
      return

    self._failed_nodes.add(failed_node)
    algorithm.handle_failure(node=failed_node)
    blocked_backups = (("Node 7", "Node 5"), ("Node 7", "Node 6"))
    for left, right in blocked_backups:
      if not any(
          {edge.get("u"), edge.get("v")} == {left, right}
          for edge in self.edges
      ):
        continue
      link = frozenset((left, right))
      self._failed_links.add(link)
      algorithm.handle_failure(link=tuple(link))

    self._invalidate_heartbeat_status("Preset 2 failures injected")
    self.run_visual_step()
    if self._active_path:
      route_text = " → ".join(map(str, self._active_path))
      self.status_var.set(
          f"Preset 2: failed {failed_node} and its backup links; "
          f"DAPR recovered route {route_text}."
      )
    else:
      self.status_var.set(
          f"Preset 2: failed {failed_node} and its backup links; "
          "DAPR found no feasible recovery route."
      )
    self._refresh_comparison()
    self._refresh_heartbeat_table()

  def _configure_critical_comparison_topology(self):
    self.source_var.set("Node 7")
    self.destination_var.set("Core")
    self.traffic_class_var.set("Critical")
    self.selected_node_var.set("Node 7")

    priority_scale = max(
        [1.0] + [
            self._dapr_priority_value(
                self._clean_edge_params(edge.get("params", {})).get("priority", 0.0)
            )
            for edge in self.edges
        ]
    )
    high_priority_links = {
        frozenset(("Node 7", "Node 4")),
        frozenset(("Node 4", "Node 1")),
        frozenset(("Node 1", "Core")),
        frozenset(("Node 7", "Node 5")),
        frozenset(("Node 5", "Node 2")),
        frozenset(("Node 2", "Core")),
    }
    for edge in self.edges:
      params = edge.get("params")
      if not isinstance(params, dict):
        params = {}
        edge["params"] = params
      if "priority" not in params:
        link = frozenset((str(edge.get("u")), str(edge.get("v"))))
        params["priority"] = (
            priority_scale if link in high_priority_links else priority_scale * 0.25
        )

    node_id = "Node 7"
    if node_id in self.nodes:
      profile = {
          "priority": "Critical",
          "traffic_class": "Critical",
          "criticality": 0.9,
      }
      self.nodes[node_id].setdefault("attributes", {}).update(profile)
      self._demo_attribute_overrides.setdefault(node_id, {}).update(profile)
    self._visual_algorithm = None
    self._visual_signature = None

  def load_traffic_comparison_preset(self):
    self.algorithm_var.set("Algo 5 - DAPR")
    self.load_algo_compare_demo()
    self._configure_critical_comparison_topology()
    self.run_visual_step()
    self._refresh_comparison()
    self.status_var.set(
        "Preset 3: Critical traffic and high-priority links configured; "
        "comparison refreshed for all five algorithms."
    )
    self._refresh_heartbeat_table()

  def _refresh_runner_controls(self):
    node_ids = [str(node_id) for node_id in self.nodes]
    for combo in (self.source_combo, self.destination_combo, self.failed_node_combo):
      combo["values"] = node_ids
    heartbeat_combos = (
        getattr(self, "heartbeat_source_combo", None),
        getattr(self, "heartbeat_target_combo", None),
        getattr(self, "heartbeat_node_combo", None),
    )
    for combo in heartbeat_combos:
      if combo is not None:
        combo["values"] = node_ids

    if not node_ids:
      self.source_var.set("")
      self.destination_var.set("")
      self.selected_node_var.set("")
      if hasattr(self, "heartbeat_source_var"):
        self.heartbeat_source_var.set("")
        self.heartbeat_target_var.set("")
        self.heartbeat_node_var.set("")
        self.heartbeat_status_var.set("Add nodes to test heartbeat reachability.")
        self._refresh_heartbeat_table()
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
    if hasattr(self, "heartbeat_source_var"):
      heartbeat_source = self.heartbeat_source_var.get()
      if heartbeat_source not in node_ids:
        self.heartbeat_source_var.set(source)
      heartbeat_target = self.heartbeat_target_var.get()
      if heartbeat_target not in node_ids:
        self.heartbeat_target_var.set(destination)
      heartbeat_node = self.heartbeat_node_var.get()
      if heartbeat_node not in node_ids:
        self.heartbeat_node_var.set(self.heartbeat_source_var.get())
      self._refresh_heartbeat_table()

  def _heartbeat_battery_ratio(self, node_id):
    attributes = self._node_attributes(node_id)
    battery = max(
          0.0,
          self._comparison_number(
              attributes.get("battery", attributes.get("energy", 1.0)), 1.0
          ),
    )
    initial = max(
          0.001,
          self._comparison_number(
              attributes.get(
                  "initial_battery",
                  attributes.get("initial_energy", battery if battery > 0 else 1.0),
              ),
              battery if battery > 0 else 1.0,
          ),
    )
    return min(1.0, battery / initial)

  def _heartbeat_priority_score(self, node_id):
    attributes = self._node_attributes(node_id)
    priority_values = {
          "critical": 1.0,
          "emergency": 1.0,
          "high": 0.85,
          "standard": 0.5,
          "normal": 0.5,
          "low": 0.25,
          "bulk": 0.1,
    }
    priority = attributes.get("priority", attributes.get("traffic_class", "Standard"))
    if isinstance(priority, str):
        priority_score = priority_values.get(priority.strip().lower(), 0.5)
    else:
        numeric_priority = self._comparison_number(priority, 0.5)
        priority_score = numeric_priority if numeric_priority <= 1.0 else numeric_priority / 10.0
    criticality = min(
          1.0,
          max(0.0, self._comparison_number(attributes.get("criticality", 0.0), 0.0)),
    )
    return min(1.0, max(0.0, max(priority_score, criticality)))

  def _heartbeat_priority_label(self, node_id):
    attributes = self._node_attributes(node_id)
    raw_priority = attributes.get("priority", attributes.get("traffic_class"))
    if isinstance(raw_priority, str):
        value = raw_priority.strip().title()
        if value in ("Critical", "Emergency", "High", "Standard", "Normal", "Low", "Bulk"):
          return "Critical" if value == "Emergency" else ("Standard" if value == "Normal" else value)
    score = self._heartbeat_priority_score(node_id)
    if score >= 0.9:
        return "Critical"
    if score >= 0.7:
        return "High"
    if score >= 0.4:
        return "Standard"
    if score >= 0.2:
        return "Low"
    return "Bulk"

  def _heartbeat_interval(self, node_id):
    battery_ratio = self._heartbeat_battery_ratio(node_id)
    priority_score = self._heartbeat_priority_score(node_id)
    interval = 1.0 + 9.0 * (1.0 - battery_ratio) ** 2
    interval += 3.0 * (1.0 - priority_score) * battery_ratio
    return min(10.0, max(1.0, interval))

  def _heartbeat_node_unavailable(self, node_id):
    attributes = self._node_attributes(node_id)
    return (
          node_id in self._failed_nodes
          or attributes.get("active", attributes.get("alive", True)) is False
          or str(attributes.get("status", "up")).lower() in ("down", "failed", "dead")
          or self._heartbeat_battery_ratio(node_id) <= 0.0
    )

  def _heartbeat_radio_range(self):
    return max(0.0, self._comparison_number(self.heartbeat_range_var.get(), 320.0))

  def _heartbeat_topology(self, ignore_failures=False, enforce_range=True):
    nodes = {}
    for node_id, visual_data in self.nodes.items():
        attributes = self._node_attributes(node_id)
        healthy = (
            attributes.get("active", attributes.get("alive", True)) is not False
            and str(attributes.get("status", "up")).lower() not in ("down", "failed", "dead")
            and self._heartbeat_battery_ratio(node_id) > 0.0
        )
        if node_id in self._failed_nodes and not ignore_failures:
          healthy = False
        nodes[str(node_id)] = {
            "active": healthy,
            "physical_pos": (visual_data.get("x", 0.0), visual_data.get("y", 0.0)),
        }

    edges = []
    out_of_range = set()
    radio_range = self._heartbeat_radio_range()
    for edge in self.edges:
        left, right = edge.get("u"), edge.get("v")
        if left not in self.nodes or right not in self.nodes:
          continue
        params = self._clean_edge_params(edge.get("params", {}))
        left_data, right_data = self.nodes[left], self.nodes[right]
        geometric_distance = math.hypot(
            float(left_data.get("x", 0.0)) - float(right_data.get("x", 0.0)),
            float(left_data.get("y", 0.0)) - float(right_data.get("y", 0.0)),
        )
        edge_range = radio_range
        declared_range = params.get("range", params.get("radio_range"))
        if declared_range is not None:
          edge_range = min(
              edge_range,
              max(0.0, self._comparison_number(declared_range, edge_range)),
          )
        in_range = geometric_distance <= edge_range
        if not in_range:
          out_of_range.add(frozenset((left, right)))
        if enforce_range and not in_range:
          continue

        active = (
            params.get("active", params.get("up", True)) is not False
            and str(params.get("status", "up")).lower() not in ("down", "failed")
        )
        if ignore_failures:
          active = True
        edges.append({
            "u": str(left),
            "v": str(right),
            "params": {
                "latency": self._comparison_number(params.get("latency", params.get("weight", 10.0)), 10.0),
                "distance": self._comparison_number(params.get("distance", params.get("weight", 10.0)), 10.0),
                "priority": self._comparison_number(params.get("priority", 0.0), 0.0),
                "utilization": self._comparison_number(params.get("utilization", 0.2), 0.2),
                "active": active,
                "bidirectional": params.get("bidirectional", True),
            },
        })
    return nodes, edges, out_of_range

  def _heartbeat_route_variant(
        self, source, target, ignore_failures=False, enforce_range=True
  ):
    nodes, edges, _ = self._heartbeat_topology(
          ignore_failures=ignore_failures, enforce_range=enforce_range
    )
    algorithm = HeartbeatReachabilityAlgorithm(
          nodes=nodes,
          edges=edges,
          max_radio_range=self._heartbeat_radio_range(),
          auto_recover=False,
    )
    if not ignore_failures:
        for node_id in self._failed_nodes:
          algorithm.handle_failure(node=str(node_id))
        for link in self._failed_links:
          algorithm.handle_failure(link=tuple(str(node_id) for node_id in link))
    return algorithm.route(str(source), str(target))

  def _heartbeat_probe(self, source, target):
    if source not in self.nodes:
        return {"reachable": False, "path": None, "reason": "Source node does not exist."}
    if target not in self.nodes:
        return {"reachable": False, "path": None, "reason": "Target node does not exist."}
    if self._heartbeat_node_unavailable(source):
        return {"reachable": False, "path": None, "reason": "Source node is failed or has no battery."}
    if self._heartbeat_node_unavailable(target):
        return {"reachable": False, "path": None, "reason": "Target node is failed or has no battery."}

    path = self._heartbeat_route_variant(source, target)
    if path:
        return {"reachable": True, "path": path, "reason": "Reachable"}

    path_without_range = self._heartbeat_route_variant(
          source, target, enforce_range=False
    )
    path_without_failures = self._heartbeat_route_variant(
          source, target, ignore_failures=True
    )
    path_without_constraints = self._heartbeat_route_variant(
          source, target, ignore_failures=True, enforce_range=False
    )
    if path_without_range:
        reason = "Blocked by an out-of-range radio link."
    elif path_without_failures:
        reason = "Blocked by a failed node or link."
    elif path_without_constraints:
        reason = "Blocked by combined failure and range constraints."
    else:
        _, _, out_of_range = self._heartbeat_topology()
        reason = (
            "No route; links are isolated or out of radio range."
            if out_of_range else "No physical route connects these nodes."
        )
    return {"reachable": False, "path": None, "reason": reason}

  def _heartbeat_sources(self):
    if self.heartbeat_inspect_all_var.get():
        return list(self.nodes)
    source = self._resolve_node_id(self.heartbeat_source_var.get())
    return [source] if source is not None else []

  def _heartbeat_selection_changed(self, event=None):
    if event is not None and event.widget not in (
        self.heartbeat_source_combo, self.heartbeat_target_combo
    ):
      return
    source = self.heartbeat_source_var.get()
    target = self.heartbeat_target_var.get()
    self._invalidate_heartbeat_status("Endpoints changed")
    self.heartbeat_status_var.set(
        f"Ready to test heartbeat reachability from {source} to {target}."
    )
    self._refresh_heartbeat_table()

  def _heartbeat_record_attempt(self, source, target):
    result = self._heartbeat_probe(source, target)
    self._heartbeat_pulse_phase = (self._heartbeat_pulse_phase + 0.17) % 1.0
    stats = self._heartbeat_stats.setdefault(
          source,
          {"sent": 0, "delivered": 0, "energy_used": 0.0, "status": "Not tested", "path": None, "monitored": False},
    )
    stats["monitored"] = True
    stats["status"] = (
          f"Reachable: {' → '.join(result['path'])}"
          if result["reachable"] else f"Failed: {result['reason']}"
    )
    stats["path"] = result["path"]
    if not self._heartbeat_node_unavailable(source):
        stats["sent"] += 1
        stats["energy_used"] += self._heartbeat_energy_per_packet
        if result["reachable"]:
          stats["delivered"] += 1
    self._heartbeat_next_due[source] = (
          self._heartbeat_elapsed + self._heartbeat_interval(source)
    )
    return result

  def test_heartbeat_reachability(self):
    target = self._resolve_node_id(self.heartbeat_target_var.get())
    if target is None:
        self.heartbeat_status_var.set("Choose a valid heartbeat target.")
        return
    sources = self._heartbeat_sources()
    if not sources:
        self.heartbeat_status_var.set("Choose a valid source node.")
        return
    results = [(source, self._heartbeat_record_attempt(source, target)) for source in sources]
    reachable = sum(1 for _, result in results if result["reachable"])
    if self.heartbeat_inspect_all_var.get():
        self.heartbeat_status_var.set(
            f"Heartbeat scan to {target}: {reachable}/{len(results)} nodes reachable."
        )
    else:
        source, result = results[0]
        if result["reachable"]:
          self.heartbeat_status_var.set(
              f"SUCCESS {source} → {target}: {' → '.join(result['path'])}"
          )
        else:
          self.heartbeat_status_var.set(
              f"FAILED {source} → {target}: {result['reason']}"
          )
    self._refresh_heartbeat_table()

  def _heartbeat_tick_seconds(self):
    return max(0.1, min(10.0, self._comparison_number(self.heartbeat_tick_var.get(), 1.0)))

  def _step_heartbeat_tick(self, refresh=True):
    self._heartbeat_elapsed += self._heartbeat_tick_seconds()
    self._heartbeat_pulse_phase = (self._heartbeat_pulse_phase + 0.1) % 1.0
    target = self._resolve_node_id(self.heartbeat_target_var.get())
    due_count = 0
    if target is not None:
        for source in self._heartbeat_sources():
          interval = self._heartbeat_interval(source)
          next_due = self._heartbeat_next_due.setdefault(
              source, self._heartbeat_elapsed + interval
          )
          if self._heartbeat_elapsed + 1e-9 >= next_due:
            self._heartbeat_record_attempt(source, target)
            due_count += 1
    if due_count:
        self.heartbeat_status_var.set(
            f"Tick at {self._heartbeat_elapsed:.1f}s: {due_count} heartbeat check(s) processed."
        )
    elif target is None:
        self.heartbeat_status_var.set("Choose a valid heartbeat target.")
    else:
        self.heartbeat_status_var.set(
            f"Tick at {self._heartbeat_elapsed:.1f}s: waiting for the next heartbeat interval."
        )
    if refresh:
        self._refresh_heartbeat_table()

  def step_heartbeat_tick(self):
    self._step_heartbeat_tick()

  def simulate_heartbeat_ticks(self):
    for _ in range(10):
        self._step_heartbeat_tick(refresh=False)
    self._refresh_heartbeat_table()

  def _heartbeat_saved_energy(self, stats):
    if not stats.get("monitored"):
        return 0.0
    baseline_sends = int(self._heartbeat_elapsed)
    baseline_energy = baseline_sends * self._heartbeat_energy_per_packet
    return max(0.0, baseline_energy - stats.get("energy_used", 0.0))

  def _refresh_heartbeat_table(self):
    if not hasattr(self, "heartbeat_table"):
        return
    current_nodes = set(self.nodes)
    for node_id in list(self._heartbeat_stats):
        if node_id not in current_nodes:
          self._heartbeat_stats.pop(node_id, None)
          self._heartbeat_next_due.pop(node_id, None)
    for row in self.heartbeat_table.get_children():
        self.heartbeat_table.delete(row)

    total_sent = total_delivered = 0
    total_energy = total_saved = 0.0
    for node_id in self.nodes:
        stats = self._heartbeat_stats.setdefault(
            node_id,
            {"sent": 0, "delivered": 0, "energy_used": 0.0, "status": "Not tested", "path": None, "monitored": False},
        )
        battery = self._heartbeat_battery_ratio(node_id)
        priority = self._heartbeat_priority_label(node_id)
        interval = self._heartbeat_interval(node_id)
        self._heartbeat_next_due.setdefault(
            node_id, self._heartbeat_elapsed + interval
        )
        saved = self._heartbeat_saved_energy(stats)
        values = (
            str(node_id),
            f"{battery * 100:.0f}%",
            priority,
            f"{interval:.1f} s",
            stats["status"],
            f"{stats['sent']} / {stats['delivered']}",
            f"{stats['energy_used']:.3f}",
            f"{saved:.3f}",
        )
        tags = ()
        if self._heartbeat_node_unavailable(node_id):
          tags = ("failed",)
        elif stats["path"]:
          tags = ("reachable",)
        self.heartbeat_table.insert("", tk.END, values=values, tags=tags)
        total_sent += stats["sent"]
        total_delivered += stats["delivered"]
        total_energy += stats["energy_used"]
        total_saved += saved

    self.heartbeat_metrics_var.set(
          f"Elapsed {self._heartbeat_elapsed:.1f}s · TX {total_sent} · "
          f"OK {total_delivered} · Used {total_energy:.3f} · "
          f"Saved vs 1s {total_saved:.3f}"
    )
    self._refresh_heartbeat_graph()

  def _refresh_heartbeat_graph(self, event=None):
    canvas = getattr(self, "heartbeat_graph_canvas", None)
    if canvas is None:
      return
    if event is not None and event.widget is not canvas:
      return
    canvas.delete("all")
    self._heartbeat_canvas_positions = {}
    width = max(1, canvas.winfo_width())
    height = max(1, canvas.winfo_height())
    if width < 40 or height < 40:
      return
    if not self.nodes:
      canvas.create_text(
          width / 2, height / 2,
          text="Add nodes and links in the Network tab to view the mesh.",
          fill="#94A3B8", font=("Segoe UI", 10),
      )
      return

    source_id = self._resolve_node_id(self.heartbeat_source_var.get())
    target_id = self._resolve_node_id(self.heartbeat_target_var.get())
    selected_id = self._resolve_node_id(self.heartbeat_node_var.get())
    node_points = {}
    for node_id, data in self.nodes.items():
      try:
        node_points[node_id] = (
            float(data.get("x", 0.0)), float(data.get("y", 0.0))
        )
      except (TypeError, ValueError):
        node_points[node_id] = (0.0, 0.0)

    x_values = [point[0] for point in node_points.values()]
    y_values = [point[1] for point in node_points.values()]
    min_x, max_x = min(x_values), max(x_values)
    min_y, max_y = min(y_values), max(y_values)
    left, right = 54.0, max(54.0, width - 54.0)
    top, bottom = 38.0, max(38.0, height - 79.0)
    for node_id, (x, y) in node_points.items():
      draw_x = (
          (left + right) / 2
          if max_x == min_x
          else left + (x - min_x) * (right - left) / (max_x - min_x)
      )
      draw_y = (
          (top + bottom) / 2
          if max_y == min_y
          else top + (y - min_y) * (bottom - top) / (max_y - min_y)
      )
      self._heartbeat_canvas_positions[node_id] = (draw_x, draw_y)

    active_links = set()
    paths = []
    for stats in self._heartbeat_stats.values():
      path = stats.get("path")
      if path and str(stats.get("status", "")).startswith("Reachable:"):
        paths.append(path)
        active_links.update(
            frozenset((path[index], path[index + 1]))
            for index in range(len(path) - 1)
        )

    radio_range = self._heartbeat_radio_range()
    for edge in self.edges:
      left_id, right_id = edge.get("u"), edge.get("v")
      if (
          left_id not in self._heartbeat_canvas_positions
          or right_id not in self._heartbeat_canvas_positions
      ):
        continue
      x1, y1 = self._heartbeat_canvas_positions[left_id]
      x2, y2 = self._heartbeat_canvas_positions[right_id]
      params = self._clean_edge_params(edge.get("params", {}))
      link = frozenset((left_id, right_id))
      failed = (
          link in self._failed_links
          or self._heartbeat_node_unavailable(left_id)
          or self._heartbeat_node_unavailable(right_id)
          or params.get("active", params.get("up", True)) is False
          or str(params.get("status", "up")).lower() in ("down", "failed")
      )
      physical_left = node_points[left_id]
      physical_right = node_points[right_id]
      edge_range = radio_range
      declared_range = params.get("range", params.get("radio_range"))
      if declared_range is not None:
        edge_range = min(
            edge_range,
            max(0.0, self._comparison_number(declared_range, edge_range)),
        )
      out_of_range = math.hypot(
          physical_left[0] - physical_right[0],
          physical_left[1] - physical_right[1],
      ) > edge_range
      if failed:
        color, line_width, dash = "#EF4444", 3, (5, 3)
      elif out_of_range:
        color, line_width, dash = "#64748B", 2, (3, 4)
      elif link in active_links:
        color, line_width, dash = "#22D3EE", 4, ()
      else:
        color, line_width, dash = self.edge_color, 2, ()
      canvas.create_line(
          x1, y1, x2, y2, fill=color, width=line_width, dash=dash,
          arrow=tk.LAST if params.get("bidirectional") is False else tk.NONE,
          tags=("heartbeat_edge",),
      )
      weight = params.get("weight")
      if weight is not None:
        label = f"w {weight}"
        label_x, label_y = (x1 + x2) / 2, (y1 + y2) / 2
        text_id = canvas.create_text(
            label_x, label_y, text=label, fill="#E2E8F0",
            font=("Segoe UI", 8, "bold"), tags=("heartbeat_edge_label",),
        )
        bounds = canvas.bbox(text_id)
        if bounds:
          canvas.create_rectangle(
              bounds[0] - 4, bounds[1] - 2, bounds[2] + 4, bounds[3] + 2,
              fill=self.pill_bg, outline=self.pill_border, width=1,
              tags=("heartbeat_edge_pill",),
          )
          canvas.tag_raise(text_id)

    for path in paths:
      path_edges = len(path) - 1
      if path_edges <= 0:
        continue
      progress = self._heartbeat_pulse_phase * path_edges
      segment = min(path_edges - 1, int(progress))
      fraction = progress - segment
      start = self._heartbeat_canvas_positions.get(path[segment])
      end = self._heartbeat_canvas_positions.get(path[segment + 1])
      if start is None or end is None:
        continue
      pulse_x = start[0] + (end[0] - start[0]) * fraction
      pulse_y = start[1] + (end[1] - start[1]) * fraction
      canvas.create_oval(
          pulse_x - 5, pulse_y - 5, pulse_x + 5, pulse_y + 5,
          fill="#F8FAFC", outline="#22D3EE", width=2,
          tags=("heartbeat_pulse",),
      )

    for node_id, (x, y) in self._heartbeat_canvas_positions.items():
      unavailable = self._heartbeat_node_unavailable(node_id)
      attributes = self._node_attributes(node_id)
      battery = self._heartbeat_battery_ratio(node_id)
      interval = self._heartbeat_interval(node_id)
      radius = 27
      if unavailable:
        fill, outline = "#991B1B", "#FCA5A5"
      else:
        fill = self.nodes[node_id].get("color", "#38BDF8")
        outline = "#34D399"
        if node_id == source_id:
          outline = "#22D3EE"
        if node_id == target_id:
          outline = "#FBBF24"
        if node_id == selected_id:
          outline = "#F8FAFC"
      canvas.create_oval(
          x - radius, y - radius, x + radius, y + radius,
          fill=fill, outline=outline, width=3 if node_id in (
              source_id, target_id, selected_id
          ) else 2,
          tags=("heartbeat_node", str(node_id)),
      )
      canvas.create_text(
          x, y - 3, text=str(node_id), fill="#FFFFFF",
          font=("Segoe UI", 8, "bold"), width=radius * 2 - 6,
          tags=("heartbeat_node_label", str(node_id)),
      )
      if unavailable:
        status_text, battery_color = "FAILED", "#FCA5A5"
      else:
        battery_color = (
            "#4ADE80" if battery >= 0.6
            else "#FBBF24" if battery >= 0.25
            else "#F87171"
        )
        status_text = attributes.get("status", "ACTIVE")
        if str(status_text).lower() not in ("active", "up", "online"):
          status_text = "ACTIVE"
      canvas.create_text(
          x, y + radius + 10, text=f"{battery * 100:.0f}% · {status_text}",
          fill=battery_color, font=("Segoe UI", 8, "bold"),
          tags=("heartbeat_node_battery", str(node_id)),
      )
      frequency = 1.0 / interval if interval > 0 else 0.0
      canvas.create_text(
          x, y + radius + 23,
          text=f"{interval:.1f}s · {frequency:.1f} Hz",
          fill="#CBD5E1", font=("Segoe UI", 8),
          tags=("heartbeat_node_interval", str(node_id)),
      )

  def _invalidate_heartbeat_status(self, reason):
    for node_id, stats in self._heartbeat_stats.items():
      if stats.get("monitored"):
        stats["status"] = f"{reason}; retest"
        stats["path"] = None
      self._heartbeat_next_due[node_id] = (
          self._heartbeat_elapsed + self._heartbeat_interval(node_id)
      )

  def _load_heartbeat_node_settings(self, event=None):
    if event is not None and event.widget is not self.heartbeat_node_combo:
      return
    node_id = self._resolve_node_id(self.heartbeat_node_var.get())
    if node_id is None:
        return
    self.heartbeat_battery_var.set(self._heartbeat_battery_ratio(node_id) * 100.0)
    self.heartbeat_priority_var.set(self._heartbeat_priority_label(node_id))
    self._refresh_heartbeat_graph()

  def apply_heartbeat_node_settings(self):
    node_id = self._resolve_node_id(self.heartbeat_node_var.get())
    if node_id is None:
        self.heartbeat_status_var.set("Choose a node to update.")
        return
    priority = self.heartbeat_priority_var.get()
    self._set_heartbeat_node_profile(
        node_id, self.heartbeat_battery_var.get(), priority
    )
    self._invalidate_heartbeat_status("Node settings changed")
    self._visual_algorithm = None
    self._visual_signature = None
    algorithm, source, destination = self._ensure_visual_algorithm()
    packet, traffic_class = self._selected_packet(source) if source is not None else (None, None)
    route = (
        self._route_algorithm(
            algorithm, source, destination, packet, traffic_class, self.edges,
            sync_recovered=True,
        )
        if algorithm is not None and source is not None else None
    )
    self._draw_visual_state(route)
    self._refresh_runner_metrics(route)
    battery_value = self._comparison_number(
        self._node_attributes(node_id).get("battery", 0.0), 0.0
    )
    self.heartbeat_status_var.set(
          f"Updated {node_id}: battery {battery_value:.3g}, priority {priority}, "
          f"heartbeat every {self._heartbeat_interval(node_id):.1f}s."
    )
    self._invalidate_heartbeat_status("Node failure state changed")
    self._refresh_comparison()
    self._refresh_heartbeat_table()

  def _set_heartbeat_node_profile(self, node_id, battery_percent, priority):
    attributes = self.nodes[node_id].setdefault("attributes", {})
    effective_attributes = self._node_attributes(node_id)
    battery = self._comparison_number(
        effective_attributes.get("battery", effective_attributes.get("energy", 1.0)),
        1.0,
    )
    initial_battery = self._comparison_number(
        effective_attributes.get(
            "initial_battery",
            effective_attributes.get("initial_energy", battery if battery > 0 else 1.0),
        ),
        battery if battery > 0 else 1.0,
    )
    initial_battery = max(0.001, initial_battery)
    priority_scores = {
        "Critical": 1.0, "High": 0.85, "Standard": 0.5, "Low": 0.25, "Bulk": 0.1,
    }
    profile = {
        "initial_battery": initial_battery,
        "battery": initial_battery * min(
            1.0, max(0.0, self._comparison_number(battery_percent, 0.0) / 100.0)
        ),
        "priority": priority,
        "criticality": priority_scores.get(priority, 0.5),
    }
    attributes.update(profile)
    if node_id in self._demo_attribute_overrides:
      self._demo_attribute_overrides[node_id].update(profile)

  def _heartbeat_node_is_critical(self, node_id):
    attributes = self._node_attributes(node_id)
    role = str(attributes.get("role", "")).strip().lower()
    priority = str(
        attributes.get("priority", attributes.get("traffic_class", ""))
    ).strip().lower()
    return (
        str(node_id).strip().lower() == "core"
        or role in ("core", "gateway", "critical")
        or priority in ("critical", "emergency")
        or self._comparison_number(attributes.get("criticality", 0.0), 0.0) >= 0.9
    )

  def _restore_heartbeat_topology(self):
    self._failed_nodes.clear()
    self._failed_links.clear()
    for node_id, node_data in self.nodes.items():
      attributes = node_data.setdefault("attributes", {})
      attributes["active"] = True
      if str(attributes.get("status", "up")).lower() in ("down", "failed", "dead"):
        attributes["status"] = "up"
      overrides = self._demo_attribute_overrides.get(node_id)
      if overrides is not None:
        overrides["active"] = True
        if str(overrides.get("status", "up")).lower() in ("down", "failed", "dead"):
          overrides["status"] = "up"
    for edge in self.edges:
      params = edge.get("params")
      if not isinstance(params, dict):
        params = {}
        edge["params"] = params
      params["active"] = True
      if "up" in params:
        params["up"] = True
      if str(params.get("status", "up")).lower() in ("down", "failed"):
        params["status"] = "up"

  def _refresh_after_heartbeat_preset(self):
    self._invalidate_heartbeat_status("Preset applied")
    self._visual_algorithm = None
    self._visual_signature = None
    algorithm, source, destination = self._ensure_visual_algorithm()
    packet, traffic_class = self._selected_packet(source) if source is not None else (None, None)
    route = (
        self._route_algorithm(
            algorithm, source, destination, packet, traffic_class, self.edges,
            sync_recovered=True,
        )
        if algorithm is not None and source is not None else None
    )
    self._draw_visual_state(route)
    self._refresh_runner_metrics(route)
    self._refresh_comparison()
    self._refresh_heartbeat_table()

  def apply_heartbeat_preset_healthy(self):
    if not self.nodes:
      self.heartbeat_status_var.set("Add nodes before applying a heartbeat preset.")
      return
    self._restore_heartbeat_topology()
    for node_id in self.nodes:
      priority = "Critical" if self._heartbeat_node_is_critical(node_id) else "High"
      self._set_heartbeat_node_profile(node_id, 95.0, priority)
    self._refresh_after_heartbeat_preset()
    self._load_heartbeat_node_settings()
    self.heartbeat_status_var.set(
        "Healthy preset applied: all nodes at 95% battery; links active."
    )

  def apply_heartbeat_preset_power_save(self):
    if not self.nodes:
      self.heartbeat_status_var.set("Add nodes before applying a heartbeat preset.")
      return
    self._restore_heartbeat_topology()
    for node_id in self.nodes:
      if self._heartbeat_node_is_critical(node_id):
        self._set_heartbeat_node_profile(node_id, 95.0, "Critical")
      else:
        self._set_heartbeat_node_profile(node_id, 20.0, "Bulk")
    self._refresh_after_heartbeat_preset()
    self._load_heartbeat_node_settings()
    self.heartbeat_status_var.set(
        "Power-save preset applied: critical nodes stay fast; other nodes use 20% battery."
    )

  def apply_heartbeat_preset_failure(self):
    if len(self.nodes) < 2:
      self.heartbeat_status_var.set(
          "Add at least two nodes before applying the failure preset."
      )
      return
    self._restore_heartbeat_topology()
    target = (
        self._resolve_node_id(self.heartbeat_target_var.get())
        or self._resolve_node_id(self.destination_var.get())
        or ("Core" if "Core" in self.nodes else next(iter(self.nodes)))
    )
    candidate_sources = []
    for source in (
        self._resolve_node_id(self.heartbeat_source_var.get()),
        self._resolve_node_id(self.source_var.get()),
        *self.nodes.keys(),
    ):
      if source is not None and source != target and source not in candidate_sources:
        candidate_sources.append(source)

    rerouted = None
    for source in candidate_sources:
      baseline = self._heartbeat_probe(source, target)
      path = baseline.get("path")
      if not baseline.get("reachable") or not path or len(path) < 2:
        continue
      for index in range(len(path) - 1):
        link = frozenset((str(path[index]), str(path[index + 1])))
        edge = next(
            (
                item for item in self.edges
                if frozenset((str(item.get("u")), str(item.get("v")))) == link
            ),
            None,
        )
        if edge is None:
          continue
        self._failed_links.add(link)
        alternative = self._heartbeat_probe(source, target)
        if (
            alternative.get("reachable")
            and alternative.get("path") != path
        ):
          rerouted = (source, alternative["path"])
          break
        self._failed_links.discard(link)
      if rerouted:
        break

    if rerouted:
      source, alternate_path = rerouted
      self.heartbeat_source_var.set(str(source))
      failure_message = (
          f"Failed link {source}—{target}; rerouted via "
          f"{' → '.join(map(str, alternate_path))}."
      )
    else:
      relay = next(
          (
              node_id for node_id in self.nodes
              if node_id != target and not self._heartbeat_node_is_critical(node_id)
          ),
          next((node_id for node_id in self.nodes if node_id != target), None),
      )
      if relay is None:
        self.heartbeat_status_var.set("No relay node is available to fail.")
        return
      self._failed_nodes.add(relay)
      self.heartbeat_node_var.set(str(relay))
      failure_message = f"Failed relay {relay}; testing remaining nodes."

    self.heartbeat_target_var.set(str(target))
    self.heartbeat_inspect_all_var.set(True)
    self._refresh_after_heartbeat_preset()
    self._load_heartbeat_node_settings()
    self.test_heartbeat_reachability()
    scan_message = self.heartbeat_status_var.get()
    self.heartbeat_status_var.set(f"{failure_message} {scan_message}")

  def set_heartbeat_node_failed(self, failed):
    node_id = self._resolve_node_id(self.heartbeat_node_var.get())
    if node_id is None:
        self.heartbeat_status_var.set("Choose a node before changing its failure state.")
        return
    if failed:
        self._failed_nodes.add(node_id)
        if self._visual_algorithm is not None:
          self._visual_algorithm.handle_failure(node=node_id)
        state_text = "failed"
    else:
        self._failed_nodes.discard(node_id)
        if self._visual_algorithm is not None:
          self._visual_algorithm.restore(node=node_id)
        state_text = "restored"
    self._invalidate_heartbeat_status("Node state changed")
    source = self._resolve_node_id(self.source_var.get())
    algorithm, source, destination = self._ensure_visual_algorithm()
    packet, traffic_class = self._selected_packet(source) if source is not None else (None, None)
    route = (
        self._route_algorithm(
            algorithm, source, destination, packet, traffic_class, self.edges,
            sync_recovered=True,
        )
        if algorithm is not None and source is not None else None
    )
    self._draw_visual_state(route)
    self._refresh_runner_metrics(route)
    self.heartbeat_status_var.set(f"Node {node_id} {state_text}.")
    self._refresh_comparison()
    self._refresh_heartbeat_table()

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
    radio_range = (
        self._heartbeat_radio_range()
        if algorithm_name == "Algo 5 - DAPR" else None
    )
    return algorithm_name, destination, node_signature, edge_signature, radio_range

  @staticmethod
  def _algorithm_specs():
    return (
        ("Algo 1 - CW-BPR", "CW-BPR", Algorithm1, "#38BDF8"),
        ("Algo 2 - HLR", "HLR", Algorithm2, "#A78BFA"),
        ("Algo 3 - PAGD", "PAGD", Algorithm3, "#34D399"),
        ("Algo 4 - ACMRH", "ACMRH", Algorithm4, "#F59E0B"),
        ("Algo 5 - DAPR", "DAPR", DAPRAlgorithm, "#F43F5E"),
    )

  @staticmethod
  def _dapr_priority_value(value):
    if isinstance(value, str):
      named_priorities = {
          "critical": 1.0, "emergency": 1.0, "high": 0.75,
          "standard": 0.5, "normal": 0.5, "low": 0.25, "bulk": 0.1,
      }
      named = named_priorities.get(value.strip().lower())
      if named is not None:
        return named
    try:
      result = float(value)
      return max(0.0, result) if math.isfinite(result) else 0.0
    except (TypeError, ValueError):
      return 0.0

  def _prepare_dapr_topology(self, nodes, edges):
    dapr_nodes = {
        str(node_id): dict(attributes)
        for node_id, attributes in nodes.items()
    }
    dapr_edges = []
    max_priority = 0.0
    for edge in edges:
      params = self._clean_edge_params(edge.get("params", {}))
      priority = self._dapr_priority_value(params.get("priority", 0.0))
      params["priority"] = priority
      max_priority = max(max_priority, priority)
      dapr_edges.append({
          "u": str(edge.get("u")),
          "v": str(edge.get("v")),
          "params": params,
      })
    return dapr_nodes, dapr_edges, max_priority

  def _dapr_packet(self, packet, traffic_class, edges):
    max_priority = max(
        (
            self._dapr_priority_value(
                self._clean_edge_params(edge.get("params", {})).get("priority", 0.0)
            )
            for edge in edges
        ),
        default=0.0,
    )
    thresholds = {"Critical": 0.8, "Standard": 0.2, "Bulk": 0.0}
    packet_data = dict(packet or {})
    packet_data["required_priority"] = (
        max_priority * thresholds.get(str(traffic_class), 0.0)
    )
    return packet_data

  def _route_algorithm(
      self, algorithm, source, destination, packet, traffic_class, edges,
      sync_recovered=False,
  ):
    if isinstance(algorithm, DAPRAlgorithm):
      algorithm.adapt_coefficients()
      route_packet = self._dapr_packet(packet, traffic_class, edges)
      route = algorithm.route(source, destination=destination, packet=route_packet)
      if sync_recovered:
        self._sync_dapr_recovered_edges(algorithm, destination)
      node_ids = {str(node_id): node_id for node_id in self.nodes}
      return [node_ids.get(str(node_id), node_id) for node_id in route] if route else None
    return algorithm.route(source, packet=packet)

  def _sync_dapr_recovered_edges(self, algorithm, destination):
    node_ids = {str(node_id): node_id for node_id in self.nodes}
    existing_links = {
        frozenset((str(edge.get("u")), str(edge.get("v"))))
        for edge in self.edges
    }
    added_link = False
    for edge in getattr(algorithm, "active_edges", ()):
      if not edge.get("synthetic"):
        continue
      link = frozenset((str(edge.get("u")), str(edge.get("v"))))
      if link in existing_links:
        continue
      left = node_ids.get(str(edge.get("u")))
      right = node_ids.get(str(edge.get("v")))
      if left is None or right is None or left == right:
        continue
      distance = max(0.01, self._comparison_number(edge.get("distance"), 1.0))
      params = {
          "weight": distance,
          "distance": distance,
          "latency": max(0.01, self._comparison_number(edge.get("latency"), 10.0)),
          "priority": self._dapr_priority_value(edge.get("priority", 0.0)),
          "utilization": max(0.0, min(1.5, self._comparison_number(edge.get("utilization"), 0.2))),
          "active": True,
          "synthetic": True,
      }
      self.create_edge(left, right, params)
      existing_links.add(link)
      added_link = True
    if added_link:
      self._visual_signature = self._topology_signature(
          self.algorithm_var.get(), destination
      )
      self._invalidate_heartbeat_status("DAPR recovered a topology link")
      self._refresh_heartbeat_table()

  def _build_visual_topology(self, destination):
    topology_nodes = {}
    for node_id in self.nodes:
      attributes = self._node_attributes(node_id)
      visual_data = self.nodes[node_id]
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
          "physical_pos": (
              visual_data.get("x", 0.0), visual_data.get("y", 0.0)
          ),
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
      algorithm_options = {}
      if algorithm_class is DAPRAlgorithm:
        topology_nodes, topology_edges, max_priority = self._prepare_dapr_topology(
            topology_nodes, topology_edges
        )
        algorithm_options = {
            "default_priority": max_priority,
            "max_radio_range": self._heartbeat_radio_range(),
            "auto_recover": True,
        }
      self._visual_algorithm = algorithm_class(
          nodes=topology_nodes,
          edges=topology_edges,
          gateways=[destination],
          **algorithm_options,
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
      elif link in self._failed_links:
        style = {"fill": "#EF4444", "width": 3, "dash": (5, 3)}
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
    algorithm_nodes = {node_id: dict(data) for node_id, data in nodes.items()}
    algorithm_edges = [
        {
            "u": edge.get("u"),
            "v": edge.get("v"),
            "params": dict(edge.get("params", {})),
        }
        for edge in edges
    ]
    algorithm_options = {}
    if algorithm_class is DAPRAlgorithm:
      algorithm_nodes, algorithm_edges, max_priority = self._prepare_dapr_topology(
          algorithm_nodes, algorithm_edges
      )
      algorithm_options = {
          "default_priority": max_priority,
          "max_radio_range": self._heartbeat_radio_range(),
          "auto_recover": True,
      }
    algorithm = algorithm_class(
        nodes=algorithm_nodes,
        edges=algorithm_edges,
        gateways=[destination],
        **algorithm_options,
    )
    for node_id in failed_nodes:
      algorithm.handle_failure(node=node_id)
    for link in failed_links:
      algorithm.handle_failure(link=tuple(link))
    return algorithm

  def _comparison_edges_with_recoveries(self, algorithm, edges):
    combined_edges = list(edges)
    if not isinstance(algorithm, DAPRAlgorithm):
      return combined_edges
    node_ids = {str(node_id): node_id for node_id in self.nodes}
    existing_links = {
        frozenset((str(edge.get("u")), str(edge.get("v"))))
        for edge in combined_edges
    }
    for edge in algorithm.active_edges:
      if not edge.get("synthetic"):
        continue
      link = frozenset((str(edge.get("u")), str(edge.get("v"))))
      if link in existing_links:
        continue
      left = node_ids.get(str(edge.get("u")))
      right = node_ids.get(str(edge.get("v")))
      if left is None or right is None:
        continue
      distance = max(0.01, self._comparison_number(edge.get("distance"), 1.0))
      combined_edges.append({
          "u": left,
          "v": right,
          "params": {
              "weight": distance,
              "distance": distance,
              "latency": max(0.01, self._comparison_number(edge.get("latency"), 10.0)),
          },
      })
      existing_links.add(link)
    return combined_edges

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
    path = (
        self._route_algorithm(
            algorithm, source, destination, packet,
            packet.get("traffic_class", "Standard"), edges,
        )
        if admitted else None
    )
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
        path_metrics = self._comparison_path_metrics(
            path, self._comparison_edges_with_recoveries(algorithm, topology_edges)
        )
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
            "drops_bulk": algorithm_metrics.get(
                "dropped_bulk", int(traffic_class == "Bulk" and not delivered)
            ),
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
          "Bulk drops (PAGD / ACMRH / DAPR): "
          f"{self._comparison_results.get('PAGD', {}).get('drops_bulk', 0)} / "
          f"{self._comparison_results.get('ACMRH', {}).get('drops_bulk', 0)} / "
          f"{self._comparison_results.get('DAPR', {}).get('drops_bulk', 0)}"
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

      route = (
          self._route_algorithm(
              algorithm, source, destination, packet, traffic_class, self.edges,
              sync_recovered=True,
          )
          if admitted else None
      )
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
    algorithm, source, destination = self._ensure_visual_algorithm()
    if algorithm is None:
      self.status_var.set("Add nodes and select a valid route first.")
      return
    self._failed_nodes.add(node_id)
    algorithm.handle_failure(node=node_id)
    try:
      packet, traffic_class = self._selected_packet(source)
      route = self._route_algorithm(
          algorithm, source, destination, packet, traffic_class, self.edges,
          sync_recovered=True,
      )
      self._draw_visual_state(route)
      self._refresh_runner_metrics(route)
      self.status_var.set(
          f"Failed node {node_id}; " +
          (f"rerouted via {' → '.join(map(str, route))}" if route else "no route remains.")
      )
      self._refresh_comparison()
      self._invalidate_heartbeat_status("Node failure state changed")
      self._refresh_heartbeat_table()
    except (KeyError, TypeError, ValueError, IndexError, RuntimeError, tk.TclError) as error:
      self.status_var.set(f"Failure recovery error: {error}")
      self._draw_visual_state(None)
      self._refresh_runner_metrics()
      self._invalidate_heartbeat_status("Node failure state changed")
      self._refresh_comparison()
      self._refresh_heartbeat_table()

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
    self._invalidate_heartbeat_status("Failure state reset")
    self._refresh_heartbeat_table()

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
    self._invalidate_heartbeat_status("Topology changed")
    self._refresh_heartbeat_table()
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
      self._refresh_heartbeat_graph()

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
        self._invalidate_heartbeat_status("Topology changed")
        self._refresh_heartbeat_table()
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
      self._refresh_heartbeat_graph()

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
      self._invalidate_heartbeat_status("Link parameters changed")
      self._refresh_heartbeat_table()
      self._refresh_comparison()

    def delete_edge():
      self.canvas.delete(edge["line"])
      self.canvas.delete(edge["pill"])
      self.canvas.delete(edge["text"])
      self.edges.remove(edge)
      self._refresh_runner_controls()
      dialog.destroy()
      self._invalidate_heartbeat_status("Link removed")
      self._refresh_heartbeat_table()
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