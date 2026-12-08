# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""RobotMission model: the environment, the ground truth and the execution of actions.

The model is the sole judge of what actually happens: robots only *propose*
actions; ``RobotMission.do`` checks that each action is feasible, applies its
consequences to the grid, and returns the new percepts of the robot.
"""

from collections import Counter

import mesa
from mesa.agent import AgentSet
from mesa.space import MultiGrid

from agents import GreenAgent, RedAgent, RobotAgent, YellowAgent
from objects import (GREEN, RED, WASTE_COLORS, YELLOW, RadioactivityAgent,
                     WasteAgent, WasteDisposalZone)

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
ACTION_TYPES = ("move", "pick", "transform", "drop", "put_away", "wait")


class RobotMission(mesa.Model):
    """Reference configuration of the brief (Section 1.5) by default."""

    def __init__(self, width=24, height=8, n_green_waste=12, n_green_robots=2,
                 n_yellow_robots=2, n_red_robots=1, capacity=2, policy="memory",
                 patience=30, max_steps=2000, seed=None):
        super().__init__(rng=seed)
        self.width, self.height = width, height
        self.zone_width = width // 3
        self.capacity = capacity
        self.max_steps = max_steps
        self.policy = policy
        self.grid = MultiGrid(width, height, torus=False)

        # Radioactivity: one passive agent per cell.
        self.radioactivity = {}
        for x in range(width):
            for y in range(height):
                cell_agent = RadioactivityAgent(self, self.zone_of(x))
                self.grid.place_agent(cell_agent, (x, y))
                self.radioactivity[(x, y)] = cell_agent

        # Disposal cell: easternmost column, middle row (fixed, not random).
        self.disposal_pos = (width - 1, height // 2)
        self.grid.place_agent(WasteDisposalZone(self), self.disposal_pos)

        # Initial green wastes, at random in z1 only.
        for _ in range(n_green_waste):
            self.grid.place_agent(WasteAgent(self, GREEN), self.random_cell(zone=1))

        # Robots. Each one starts at a random cell of its "home" zone.
        self.carried = {}  # robot unique_id -> list of WasteAgent it physically holds
        robots = []
        for cls, n, home in ((GreenAgent, n_green_robots, 1),
                             (YellowAgent, n_yellow_robots, 2),
                             (RedAgent, n_red_robots, 3)):
            for _ in range(n):
                robot = cls(self, policy=policy, patience=patience)
                self.grid.place_agent(robot, self.random_cell(zone=home))
                self.carried[robot.unique_id] = []
                robots.append(robot)
        self.robots = AgentSet(robots, random=self.random)
        for robot in self.robots:
            robot.percepts = self.perceive(robot, action_ok=True)

        # Counters used as metrics.
        self.stored = 0
        self.transformations = Counter()
        self.action_counts = Counter()
        self.failed_counts = Counter()
        self.completion_step = None

        self.datacollector = mesa.DataCollector(model_reporters={
            "green_on_grid": lambda m: m.count_on_grid(GREEN),
            "yellow_on_grid": lambda m: m.count_on_grid(YELLOW),
            "red_on_grid": lambda m: m.count_on_grid(RED),
            "carried": lambda m: sum(len(v) for v in m.carried.values()),
            "stored": lambda m: m.stored,
            "remaining_wastes": lambda m: m.remaining_wastes(),
            "moves": lambda m: m.action_counts["move"],
            "waits": lambda m: m.action_counts["wait"],
            "failed_actions": lambda m: sum(m.failed_counts.values()),
            "lone_drops": lambda m: m.action_counts["lone_drop"],
        })
        self.datacollector.collect(self)

    # ------------------------------------------------------------------ #
    # Geometry
    # ------------------------------------------------------------------ #
    def zone_of(self, x):
        return min(3, x // self.zone_width + 1)

    def random_cell(self, zone):
        x0 = (zone - 1) * self.zone_width
        x1 = self.width - 1 if zone == 3 else zone * self.zone_width - 1
        return (self.random.randint(x0, x1), self.random.randint(0, self.height - 1))

    # ------------------------------------------------------------------ #
    # Simulation loop
    # ------------------------------------------------------------------ #
    def step(self):
        # One activation per robot, in a random order redrawn at every step.
        self.robots.shuffle_do("step_agent")
        self.datacollector.collect(self)
        if self.remaining_wastes() == 0:
            self.completion_step = self.steps
            self.running = False
        elif self.steps >= self.max_steps:
            self.running = False

    # ------------------------------------------------------------------ #
    # Perception: what the environment lets a robot see
    # ------------------------------------------------------------------ #
    def perceive(self, robot, action_ok):
        """Percepts of a robot: its own cell and the four adjacent cells.

        The robot gets the zone label (low / medium / high), never the
        radioactivity value itself.
        """
        x, y = robot.pos
        cells = {}
        for dx, dy in ((0, 0),) + DIRECTIONS:
            cell = (x + dx, y + dy)
            if self.grid.out_of_bounds(cell):
                continue
            contents = self.grid.get_cell_list_contents([cell])
            cells[cell] = {
                "wastes": dict(Counter(a.color for a in contents if isinstance(a, WasteAgent))),
                "robots": [a.unique_id for a in contents
                           if isinstance(a, RobotAgent) and a is not robot],
                "zone": self.radioactivity[cell].zone_label,
                "disposal": any(isinstance(a, WasteDisposalZone) for a in contents),
            }
        return {
            "step": self.steps,
            "position": robot.pos,
            "zone": cells[robot.pos]["zone"],
            "carrying": [w.color for w in self.carried[robot.unique_id]],
            "action_ok": action_ok,
            "cells": cells,
        }

    # ------------------------------------------------------------------ #
    # Execution of actions
    # ------------------------------------------------------------------ #
    def do(self, robot, action):
        """Check that the action is feasible, apply it, return the new percepts."""
        kind = action.get("type") if isinstance(action, dict) else None
        handler = {
            "move": self._do_move,
            "pick": self._do_pick,
            "transform": self._do_transform,
            "drop": self._do_drop,
            "put_away": self._do_put_away,
            "wait": lambda r, a: True,
        }.get(kind)
        ok = handler(robot, action) if handler else False
        self.action_counts[kind] += 1
        if ok and kind == "drop" and action.get("lone"):
            self.action_counts["lone_drop"] += 1
        if not ok:
            self.failed_counts[kind] += 1
        return self.perceive(robot, action_ok=ok)

    def _do_move(self, robot, action):
        direction = tuple(action.get("direction", ()))
        if direction not in DIRECTIONS:
            return False
        target = (robot.pos[0] + direction[0], robot.pos[1] + direction[1])
        if self.grid.out_of_bounds(target):
            return False
        if self.zone_of(target[0]) > robot.max_zone:  # never leaves its allowed zones
            return False
        self.grid.move_agent(robot, target)
        return True

    def _do_pick(self, robot, action):
        colour = action.get("color", robot.input_color)
        held = self.carried[robot.unique_id]
        if colour != robot.input_color or len(held) >= self.capacity:
            return False
        here = [a for a in self.grid.get_cell_list_contents([robot.pos])
                if isinstance(a, WasteAgent) and a.color == colour]
        if not here:  # the robot may believe there is a waste, and be wrong
            return False
        waste = here[0]
        self.grid.remove_agent(waste)
        held.append(waste)
        return True

    def _do_transform(self, robot, action):
        held = self.carried[robot.unique_id]
        inputs = [w for w in held if w.color == robot.input_color]
        if robot.output_color is None or len(inputs) < 2:
            return False
        for waste in inputs[:2]:
            held.remove(waste)
            waste.remove()
        held.append(WasteAgent(self, robot.output_color))
        self.transformations[robot.output_color] += 1
        return True

    def _do_drop(self, robot, action):
        held = self.carried[robot.unique_id]
        colour = action.get("color")
        matching = [w for w in held if colour is None or w.color == colour]
        if not matching:
            return False
        waste = matching[0]
        held.remove(waste)
        self.grid.place_agent(waste, robot.pos)
        return True

    def _do_put_away(self, robot, action):
        held = self.carried[robot.unique_id]
        reds = [w for w in held if w.color == RED]
        if robot.pos != self.disposal_pos or not reds:
            return False
        held.remove(reds[0])
        reds[0].remove()
        self.stored += 1
        return True

    # ------------------------------------------------------------------ #
    # Metrics
    # ------------------------------------------------------------------ #
    def count_on_grid(self, colour):
        return sum(1 for w in self.agents_by_type.get(WasteAgent, [])
                   if w.pos is not None and w.color == colour)

    def remaining_wastes(self):
        """Wastes not stored yet (on the grid or carried)."""
        return len(self.agents_by_type.get(WasteAgent, []))
