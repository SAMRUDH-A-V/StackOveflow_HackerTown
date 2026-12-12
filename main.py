import math
import tkinter as tk
from tkinter import colorchooser, simpledialog
import custom_algo1  


class InteractiveNetworkGraph:

  def __init__(self, root):
    self.root = root
    self.root.title("Interactive Network Graph Builder")
    self.root.geometry("1100x750")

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

    # Interaction states
    self.drag_node_id = None
    self.connect_start_id = None
    self.temp_line = None
    self.drag_moved = False

    self._setup_ui()
    self._seed_initial_graph()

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

    # Main Deep-Colored Canvas
    self.canvas = tk.Canvas(
        self.root, bg=self.bg_color, highlightthickness=0, cursor="arrow"
    )
    self.canvas.pack(fill=tk.BOTH, expand=True)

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

  def create_node(self, node_id, x, y, color="#38BDF8", radius=26):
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
    }
    self._layer_items()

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
      dialog.destroy()

    def delete_edge():
      self.canvas.delete(edge["line"])
      self.canvas.delete(edge["pill"])
      self.canvas.delete(edge["text"])
      self.edges.remove(edge)
      dialog.destroy()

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
    self.node_counter = 1


if __name__ == "__main__":
  root = tk.Tk()
  app = InteractiveNetworkGraph(root)
  root.mainloop()