# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Interactive visualisation (Mesa 3 SolaraViz).

    solara run server.py

Then open the address printed in the terminal (usually http://localhost:8765).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import solara  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402
import mesa.visualization.solara_viz as solara_viz  # noqa: E402
from mesa.visualization import SolaraViz, make_plot_component  # noqa: E402

from agents import RobotAgent  # noqa: E402
from model import RobotMission  # noqa: E402
from objects import WasteAgent  # noqa: E402

WASTE_COLOURS = {"green": "#2E9E5B", "yellow": "#D4A017", "red": "#C8402F"}
ROBOT_LETTER = {"green": "G", "yellow": "Y", "red": "R"}
TEXT = "#333333"
# Sequential, single hue (light -> dark) for radioactivity, so that it never
# competes with the waste colours.
RADIOACTIVITY_CMAP = matplotlib.colors.LinearSegmentedColormap.from_list(
    "radioactivity", ["#F5F7FB", "#AEB9D3"])
# Position of each waste colour inside a cell, so that colours never overlap.
WASTE_OFFSET = {"green": (-0.28, 0.22), "yellow": (0.0, 0.22), "red": (0.28, 0.22)}


def full_width_layout(num_components):
    """Mesa puts every component in a half-width card by default: use the full width instead.

    The cards can still be moved and resized with the mouse.
    """
    heights = [15, 4, 11]
    layout, y = [], 0
    for i in range(num_components):
        h = heights[i] if i < len(heights) else 10
        layout.append({"i": i, "w": 12, "h": h, "moved": False, "x": 0, "y": y})
        y += h
    return layout


solara_viz.make_initial_grid_layout = full_width_layout


def draw_grid(model):
    fig, ax = plt.subplots(figsize=(14, 5.4))
    w, h = model.width, model.height

    # Radioactivity background (the true value: only the visualisation sees it).
    values = [[model.radioactivity[(x, y)].radioactivity for x in range(w)] for y in range(h)]
    ax.imshow(values, origin="lower", cmap=RADIOACTIVITY_CMAP, vmin=0, vmax=1,
              extent=(-0.5, w - 0.5, -0.5, h - 0.5))
    for k, label in enumerate(("z1 - low", "z2 - medium", "z3 - high")):
        x0 = k * model.zone_width - 0.5
        if k > 0:
            ax.axvline(x0, color="#7A869F", linewidth=1.5)
        ax.text(x0 + model.zone_width / 2, h - 0.45, label, ha="center", va="bottom",
                color=TEXT, fontsize=13)

    # Disposal cell.
    dx, dy = model.disposal_pos
    ax.add_patch(Rectangle((dx - 0.5, dy - 0.5), 1, 1, facecolor="#333333", alpha=0.85))
    ax.text(dx, dy - 0.28, "store", ha="center", va="center", color="white", fontsize=9)

    # Wastes on the grid: one square per colour, with the count when > 1.
    counts = {}
    for waste in model.agents_by_type.get(WasteAgent, []):
        if waste.pos is not None:
            key = (waste.pos, waste.color)
            counts[key] = counts.get(key, 0) + 1
    for ((x, y), colour), n in counts.items():
        ox, oy = WASTE_OFFSET[colour]
        ax.add_patch(Rectangle((x + ox - 0.13, y + oy - 0.13), 0.26, 0.26,
                               facecolor=WASTE_COLOURS[colour], edgecolor="white", linewidth=1))
        if n > 1:
            ax.text(x + ox, y + oy + 0.15, str(n), ha="center", va="bottom", fontsize=9, color=TEXT)

    # Robots: circles with a letter; what they carry is written underneath.
    per_cell = {}
    for robot in model.robots:
        per_cell.setdefault(robot.pos, []).append(robot)
    for (x, y), robots in per_cell.items():
        for i, robot in enumerate(robots):
            cx = x + (i - (len(robots) - 1) / 2) * 0.32
            cy = y - 0.12
            ax.add_patch(Circle((cx, cy), 0.24, facecolor=WASTE_COLOURS[robot.robot_type],
                                edgecolor="#222222", linewidth=1.2, zorder=3))
            ax.text(cx, cy, ROBOT_LETTER[robot.robot_type], ha="center", va="center",
                    color="white", fontsize=11, fontweight="bold", zorder=4)
            held = model.carried[robot.unique_id]
            if held:
                tag = "".join(w.color[0] for w in held)
                ax.text(cx, cy - 0.28, tag, ha="center", va="top", fontsize=10, color=TEXT,
                        fontweight="bold", zorder=4)

    ax.set_xlim(-0.5, w - 0.5)
    ax.set_ylim(-0.75, h + 0.3)
    ax.set_xticks(range(w))
    ax.set_yticks(range(h))
    ax.tick_params(labelsize=9, colors="#777777", length=0)
    ax.set_aspect("equal")
    for spine in ax.spines.values():
        spine.set_visible(False)
    status = (f"step {model.steps} - stored {model.stored}/3 - "
              f"wastes not stored yet: {model.remaining_wastes()} - "
              f"failed actions: {sum(model.failed_counts.values())}")
    if model.completion_step:
        status += f" - MISSION COMPLETED in {model.completion_step} steps"
    ax.set_title(status, loc="left", fontsize=13, color=TEXT)
    fig.tight_layout()
    return fig


def grid_view(model):
    fig = draw_grid(model)
    plt.close(fig)
    return solara.FigureMatplotlib(fig, format="png")


def legend_view(model):
    return solara.Markdown(
        "**Legend.** Circles = robots (G green, Y yellow, R red); letters under a robot = "
        "wastes it carries (g/y/r). Small squares = wastes on the ground (number = how many). "
        "Background = radioactivity (darker = higher). Dark cell = waste disposal zone."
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

plot_wastes = make_plot_component({
    "green_on_grid": WASTE_COLOURS["green"],
    "yellow_on_grid": WASTE_COLOURS["yellow"],
    "red_on_grid": WASTE_COLOURS["red"],
    "stored": "#3F5BA9",
})

page = SolaraViz(
    RobotMission(seed=0),
    components=[grid_view, legend_view, plot_wastes],
    model_params=model_params,
    name="Robot mission - group 15",
)
