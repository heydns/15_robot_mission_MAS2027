# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Checks of the constraints of the brief.  Run with:  python -m pytest -q"""

import copy
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import GreenAgent, RedAgent, YellowAgent, make_knowledge  # noqa: E402
from model import RobotMission  # noqa: E402
from objects import GREEN, RED, YELLOW, WasteAgent  # noqa: E402

# Value of each waste in "green-waste units": 2 green -> 1 yellow, 2 yellow -> 1 red.
UNITS = {GREEN: 1, YELLOW: 2, RED: 4}


def total_units(model):
    on_grid_or_carried = sum(UNITS[w.color] for w in model.agents_by_type.get(WasteAgent, []))
    return on_grid_or_carried + UNITS[RED] * model.stored


def test_reference_configuration():
    m = RobotMission(seed=0)
    assert (m.grid.width, m.grid.height) == (24, 8)
    assert m.disposal_pos == (23, 4)
    greens = [w for w in m.agents_by_type[WasteAgent] if w.color == GREEN]
    assert len(greens) == 12 and all(w.pos[0] < 8 for w in greens)
    types = sorted(r.robot_type for r in m.robots)
    assert types == ["green", "green", "red", "yellow", "yellow"]


@pytest.mark.parametrize("policy", ["memory", "reflex"])
def test_robots_stay_in_their_zones_and_wastes_are_conserved(policy):
    m = RobotMission(seed=1, policy=policy)
    limits = {"green": 7, "yellow": 15, "red": 23}
    for _ in range(300):
        m.step()
        for r in m.robots:
            assert r.pos[0] <= limits[r.robot_type]
            assert len(m.carried[r.unique_id]) <= 2
        assert total_units(m) == 12
        if not m.running:
            break


def test_memory_policy_completes_on_the_ten_reference_seeds():
    for seed in range(10):
        m = RobotMission(seed=seed, policy="memory")
        while m.running:
            m.step()
        assert m.completion_step is not None, f"seed {seed} did not complete"
        assert m.stored == 3


def test_same_seed_same_run():
    a, b = RobotMission(seed=4), RobotMission(seed=4)
    while a.running:
        a.step()
    while b.running:
        b.step()
    assert a.completion_step == b.completion_step
    assert a.action_counts == b.action_counts


def test_model_rejects_infeasible_actions():
    m = RobotMission(seed=0)
    green = next(r for r in m.robots if r.robot_type == "green")
    m.grid.move_agent(green, (7, 0))
    # a green robot cannot enter z2
    assert m.do(green, {"type": "move", "direction": (1, 0)})["action_ok"] is False
    # cannot transform with fewer than 2 green wastes
    assert m.do(green, {"type": "transform"})["action_ok"] is False
    # cannot pick a waste that is not there, nor a waste of another colour
    m.grid.move_agent(green, (7, 7))
    for w in list(m.grid.get_cell_list_contents([(7, 7)])):
        if isinstance(w, WasteAgent):
            m.grid.remove_agent(w)
    assert m.do(green, {"type": "pick", "color": GREEN})["action_ok"] is False
    assert m.do(green, {"type": "pick", "color": RED})["action_ok"] is False
    # an unknown action is rejected, not executed
    assert m.do(green, {"type": "teleport"})["action_ok"] is False


def test_deliberate_only_reads_its_argument():
    """deliberate() works on a knowledge dict detached from any model, and does not modify it."""
    for cls in (GreenAgent, YellowAgent, RedAgent):
        k = make_knowledge(robot_type=cls.robot_type, input_color=cls.input_color,
                           output_color=cls.output_color, max_x=cls.max_zone * 8 - 1,
                           patrol=cls.patrol_cells(24, 8, 8), depot=cls.depot_cell(8, 8),
                           width=24, height=8, capacity=2, policy="memory", patience=30,
                           rng=random.Random(0))
        k["pos"] = (3, 3)
        k["map"][(3, 3)] = {"wastes": {cls.input_color: 1}, "seen": 0, "zone": "low"}
        before = copy.deepcopy({key: v for key, v in k.items() if key != "rng"})
        action = cls.deliberate(k)
        assert action == {"type": "pick", "color": cls.input_color}
        assert {key: v for key, v in k.items() if key != "rng"} == before
