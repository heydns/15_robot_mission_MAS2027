# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Interactive visualisation (Mesa 3 SolaraViz), "control room" style.

    solara run server.py

Then open the address printed in the terminal (usually http://localhost:8765).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import solara  # noqa: E402
from matplotlib.patches import (Circle, FancyBboxPatch, Polygon,  # noqa: E402
                                RegularPolygon, Wedge)
import mesa.visualization.solara_viz as solara_viz  # noqa: E402
from mesa.visualization import SolaraViz  # noqa: E402

from model import RobotMission  # noqa: E402
from objects import WasteAgent  # noqa: E402

# Palette: dark control-room background; waste colours kept for identity.
BG = "#0B1220"
PANEL = "#111A2C"
INK = "#D8E1F0"
MUTED = "#7F8BA3"
GRIDLINE = "#22304A"
WASTE = {"green": "#3DDC84", "yellow": "#FFC83D", "red": "#FF5A4E"}
ROBOT_FILL = {"green": "#0F3B26", "yellow": "#4A3A0C", "red": "#4D1612"}
LETTER = {"green": "G", "yellow": "Y", "red": "R"}
STORED_COLOUR = "#7FB2FF"
# Radioactivity: one violet hue, dark -> brighter, so it never competes with the waste colours.
RADIOACTIVITY_CMAP = matplotlib.colors.LinearSegmentedColormap.from_list(
    "radioactivity", ["#151D33", "#3A2E6B"])
MONO = "monospace"
# Position of each waste colour inside a cell, so that colours never overlap.
WASTE_OFFSET = {"green": (-0.27, 0.24), "yellow": (0.0, 0.24), "red": (0.27, 0.24)}


def full_width_layout(num_components):
    """Mesa puts every component in a half-width card by default: use the full width instead.

    The cards can still be moved and resized with the mouse.
    """
    heights = [15, 10, 4]
    layout, y = [], 0
    for i in range(num_components):
        h = heights[i] if i < len(heights) else 10
        layout.append({"i": i, "w": 12, "h": h, "moved": False, "x": 0, "y": y})
        y += h
    return layout


solara_viz.make_initial_grid_layout = full_width_layout


def _diamond(ax, x, y, size, colour):
    """A waste: a glowing diamond."""
    pts = [(x, y + size), (x + size, y), (x, y - size), (x - size, y)]
    ax.add_patch(Circle((x, y), size * 1.5, facecolor=colour, alpha=0.18, linewidth=0, zorder=2))
    ax.add_patch(Polygon(pts, closed=True, facecolor=colour, edgecolor=BG, linewidth=1, zorder=3))


def _trefoil(ax, x, y, r):
    """The disposal cell: a radiation trefoil."""
    ax.add_patch(Circle((x, y), r * 1.25, facecolor="#FFC83D", alpha=0.15, linewidth=0, zorder=2))
    ax.add_patch(Circle((x, y), r, facecolor="#FFC83D", edgecolor=BG, linewidth=1, zorder=3))
    for start in (0, 120, 240):
        ax.add_patch(Wedge((x, y), r * 0.85, start + 30, start + 90, width=r * 0.55,
                           facecolor=BG, linewidth=0, zorder=4))
    ax.add_patch(Circle((x, y), r * 0.16, facecolor=BG, linewidth=0, zorder=4))


def draw_grid(model):
    w, h = model.width, model.height
    fig, ax = plt.subplots(figsize=(14, 5.6), facecolor=BG)
    ax.set_facecolor(BG)

    # Cells as separate tiles, shaded by the true radioactivity (only the viewer sees it).
    for x in range(w):
        for y in range(h):
            level = model.radioactivity[(x, y)].radioactivity
            ax.add_patch(FancyBboxPatch((x - 0.44, y - 0.44), 0.88, 0.88,
                                        boxstyle="round,pad=0,rounding_size=0.12",
                                        facecolor=RADIOACTIVITY_CMAP(level), linewidth=0, zorder=1))

    # Zone borders and labels.
    for k, (name, level) in enumerate((("Z1", "LOW"), ("Z2", "MEDIUM"), ("Z3", "HIGH"))):
        x0 = k * model.zone_width - 0.5
        if k > 0:
            ax.plot([x0, x0], [-0.5, h - 0.5], color=MUTED, linewidth=1.2, linestyle=(0, (2, 3)),
                    zorder=1.5)
        ax.text(x0 + 0.15, h - 0.35, f"{name} // {level} RADIATION", ha="left", va="bottom",
                color=MUTED, fontsize=10, family=MONO)
    # Hand-over columns, discreetly marked.
    for col in (model.zone_width - 1, 2 * model.zone_width - 1):
        ax.plot([col, col], [-0.5, h - 0.5], color="#5B6B8C", linewidth=0.6, alpha=0.5, zorder=1.4)

    # Disposal cell.
    dx, dy = model.disposal_pos
    _trefoil(ax, dx, dy, 0.34)

    # Wastes on the ground: one diamond per colour, with the count when > 1.
    counts = {}
    for waste in model.agents_by_type.get(WasteAgent, []):
        if waste.pos is not None:
            key = (waste.pos, waste.color)
            counts[key] = counts.get(key, 0) + 1
    for ((x, y), colour), n in counts.items():
        ox, oy = WASTE_OFFSET[colour]
        _diamond(ax, x + ox, y + oy, 0.13, WASTE[colour])
        if n > 1:
            ax.text(x + ox, y + oy + 0.17, f"x{n}", ha="center", va="bottom", fontsize=8,
                    color=INK, family=MONO, zorder=5)

    # Robots: hexagons with their letter; carried wastes as small dots underneath.
    per_cell = {}
    for robot in model.robots:
        per_cell.setdefault(robot.pos, []).append(robot)
    for (x, y), robots in per_cell.items():
        for i, robot in enumerate(robots):
            cx = x + (i - (len(robots) - 1) / 2) * 0.34
            cy = y - 0.1
            colour = WASTE[robot.robot_type]
            ax.add_patch(RegularPolygon((cx, cy), numVertices=6, radius=0.33, facecolor=colour,
                                        alpha=0.15, linewidth=0, zorder=5))
            ax.add_patch(RegularPolygon((cx, cy), numVertices=6, radius=0.25,
                                        facecolor=ROBOT_FILL[robot.robot_type], edgecolor=colour,
                                        linewidth=2, zorder=6))
            ax.text(cx, cy, LETTER[robot.robot_type], ha="center", va="center", color=colour,
                    fontsize=11, family=MONO, fontweight="bold", zorder=7)
            held = model.carried[robot.unique_id]
            for j, waste in enumerate(held):
                px = cx + (j - (len(held) - 1) / 2) * 0.18
                ax.add_patch(Circle((px, cy - 0.36), 0.08, facecolor=WASTE[waste.color],
                                    edgecolor=BG, linewidth=0.8, zorder=7))

    ax.set_xlim(-0.6, w - 0.4)
    ax.set_ylim(-0.75, h + 0.25)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)

    status = (f"T+{model.steps:04d}   |   STORED {model.stored:02d}   |   "
              f"PENDING {model.remaining_wastes():02d}   |   "
              f"REJECTED ACTIONS {sum(model.failed_counts.values()):02d}   |   "
              f"POLICY {model.policy.upper()}")
    colour = INK
    if model.completion_step:
        status += f"   |   MISSION COMPLETE @ T+{model.completion_step:04d}"
        colour = WASTE["green"]
    ax.set_title(status, loc="left", fontsize=12, color=colour, family=MONO, pad=10)
    fig.tight_layout()
    return fig


def draw_curves(model):
    df = model.datacollector.get_model_vars_dataframe()
    fig, ax = plt.subplots(figsize=(14, 3.6), facecolor=BG)
    ax.set_facecolor(PANEL)
    series = (("green_on_grid", WASTE["green"], "green on ground"),
              ("yellow_on_grid", WASTE["yellow"], "yellow on ground"),
              ("red_on_grid", WASTE["red"], "red on ground"),
              ("stored", STORED_COLOUR, "stored"))
    for column, colour, label in series:
        ax.plot(df.index, df[column], color=colour, linewidth=2, label=label,
                drawstyle="steps-post")
    ax.grid(True, color=GRIDLINE, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.set_xlabel("step", color=MUTED, family=MONO)
    ax.set_ylabel("wastes", color=MUTED, family=MONO)
    ax.set_xlim(0, max(10, len(df) - 1))
    ax.set_ylim(0, max(12, df[[c for c, _, _ in series]].values.max()) + 1)
    legend = ax.legend(frameon=False, loc="upper right", ncol=4, prop={"family": MONO, "size": 9})
    for text in legend.get_texts():
        text.set_color(INK)
    ax.set_title("WASTE TELEMETRY", loc="left", fontsize=11, color=MUTED, family=MONO)
    fig.tight_layout()
    return fig


def grid_view(model):
    fig = draw_grid(model)
    plt.close(fig)
    return solara.FigureMatplotlib(fig, format="png")


def curves_view(model):
    fig = draw_curves(model)
    plt.close(fig)
    return solara.FigureMatplotlib(fig, format="png")


def legend_view(model):
    return solara.Markdown(
        "**Legend.** Hexagons = robots (G green, Y yellow, R red); dots under a robot = wastes "
        "it carries. Diamonds = wastes on the ground (xN = how many). Tile shade = radioactivity "
        "(brighter = higher). Trefoil = waste disposal zone. Thin vertical lines = hand-over "
        "columns (x = 7 and x = 15)."
    )


model_params = {
    "seed": {"type": "SliderInt", "value": 0, "label": "Seed", "min": 0, "max": 9, "step": 1},
    "policy": {"type": "Select", "value": "memory", "values": ["memory", "reflex"],
               "label": "Robot policy"},
    "n_green_waste": {"type": "SliderInt", "value": 12, "label": "Initial green wastes",
                      "min": 2, "max": 30, "step": 1},
    "n_green_robots": {"type": "SliderInt", "value": 2, "label": "Green robots",
                       "min": 1, "max": 5, "step": 1},
    "n_yellow_robots": {"type": "SliderInt", "value": 2, "label": "Yellow robots",
                        "min": 1, "max": 5, "step": 1},
    "n_red_robots": {"type": "SliderInt", "value": 1, "label": "Red robots",
                     "min": 1, "max": 5, "step": 1},
    "patience": {"type": "SliderInt", "value": 30, "label": "Patience before leaving a lone waste",
                 "min": 5, "max": 100, "step": 5},
}

page = SolaraViz(
    RobotMission(seed=0),
    components=[grid_view, curves_view, legend_view],
    model_params=model_params,
    name="Robot mission - group 15",
)
