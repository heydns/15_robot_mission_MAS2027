# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Robot agents: GreenAgent, YellowAgent, RedAgent.

Each robot runs the procedural loop required by the brief:

    update(self.knowledge, percepts)
    action = deliberate(self.knowledge)
    percepts = self.model.do(self, action)

Separation of concerns
----------------------
* The MODEL owns the ground truth (positions, wastes, what each robot physically
  carries) and is the only one allowed to change it, in ``Model.do``.
* The ROBOT only owns ``self.knowledge`` (its beliefs). ``deliberate`` is a pure
  function of that dictionary: it never reads the grid, the model or any global.

Two policies are available (``policy`` parameter):
* ``"reflex"``  - simple reflex agent: condition-action rules on the current
                   percept only, random walk otherwise, no memory.
* ``"memory"``  - model-based agent: keeps a map of what it has seen, goes to the
                   nearest known waste, explores the least recently seen cells,
                   and follows the hand-over convention (see README).
"""

import random

import mesa

from objects import GREEN, RED, YELLOW

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))  # east, west, north, south
HISTORY_LENGTH = 50


# --------------------------------------------------------------------------- #
# Knowledge base
# --------------------------------------------------------------------------- #
def make_knowledge(robot_type, input_color, output_color, max_x, patrol, depot,
                   width, height, capacity, policy, patience, rng):
    """Initial knowledge of a robot.

    What a robot knows a priori: the size of the map, the eastern limit of the
    zones it may enter, where its input wastes are handed over (``patrol``) and
    the meeting cell used to pair lone wastes (``depot``). It knows nothing about
    the contents of the cells: this is learnt through percepts.
    """
    return {
        # static, given at creation
        "type": robot_type,
        "input": input_color,          # colour it collects
        "output": output_color,        # colour it produces (None for the red robot)
        "max_x": max_x,                # easternmost column it may enter
        "patrol": patrol,              # cells where its input can appear
        "depot": depot,                # meeting cell for lone wastes
        "width": width,
        "height": height,
        "capacity": capacity,
        "policy": policy,
        "patience": patience,          # steps without progress before giving a lone waste up
        "rng": rng,                    # the robot's own source of randomness
        # dynamic, updated by update()
        "step": 0,
        "pos": None,
        "zone": None,
        "carrying": [],
        "last_percepts": {},           # cells perceived at the last step (used by the reflex policy)
        "map": {},                     # cell -> {"wastes": {colour: n}, "seen": step, "zone": label}
        "disposal": None,              # position of the disposal cell once seen
        "abandoned": {},               # cell -> number of lone wastes I dropped there
        "last_progress": 0,            # last step with a pick / transform / drop / new waste seen
        "last_action": None,
        "history": [],                 # (step, action, success) of the last steps
    }


def update(knowledge, percepts):
    """Integrate the percepts returned by Model.do into the knowledge base."""
    t = percepts["step"]
    pos = percepts["position"]
    last = knowledge["last_action"]
    ok = percepts["action_ok"]

    knowledge["step"] = t
    knowledge["pos"] = pos
    knowledge["zone"] = percepts["zone"]
    knowledge["carrying"] = list(percepts["carrying"])
    knowledge["last_percepts"] = percepts["cells"]

    if last is not None:
        knowledge["history"].append((t, last, ok))
        if len(knowledge["history"]) > HISTORY_LENGTH:
            knowledge["history"].pop(0)
        if ok and last["type"] in ("pick", "transform", "drop", "put_away"):
            knowledge["last_progress"] = t
        if ok and last["type"] == "drop" and last.get("lone"):
            knowledge["abandoned"][pos] = knowledge["abandoned"].get(pos, 0) + 1

    my_input = knowledge["input"]
    for cell, content in percepts["cells"].items():
        previous = knowledge["map"].get(cell)
        before = previous["wastes"].get(my_input, 0) if previous else 0
        now = content["wastes"].get(my_input, 0)
        knowledge["map"][cell] = {"wastes": dict(content["wastes"]), "seen": t,
                                  "zone": content["zone"]}
        if content["disposal"]:
            knowledge["disposal"] = cell
        if now > before:
            knowledge["last_progress"] = t  # a new waste to collect was discovered
        if cell in knowledge["abandoned"]:  # someone took some of the wastes I left
            knowledge["abandoned"][cell] = min(knowledge["abandoned"][cell], now)
            if knowledge["abandoned"][cell] == 0:
                del knowledge["abandoned"][cell]


# --------------------------------------------------------------------------- #
# Deliberation helpers (pure functions of the knowledge)
# --------------------------------------------------------------------------- #
def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def allowed(knowledge, cell):
    x, y = cell
    return 0 <= x <= knowledge["max_x"] and 0 <= y < knowledge["height"]


def move_towards(knowledge, target):
    """One step along a shortest path (Manhattan) towards target."""
    x, y = knowledge["pos"]
    tx, ty = target
    options = []
    if tx != x:
        options.append((1 if tx > x else -1, 0))
    if ty != y:
        options.append((0, 1 if ty > y else -1))
    if not options:
        return {"type": "wait"}
    return {"type": "move", "direction": knowledge["rng"].choice(options)}


def random_move(knowledge):
    x, y = knowledge["pos"]
    options = [d for d in DIRECTIONS if allowed(knowledge, (x + d[0], y + d[1]))]
    return {"type": "move", "direction": knowledge["rng"].choice(options)}


def available(knowledge, cell, colour, holding):
    """Number of wastes of `colour` at `cell` that the robot should consider.

    When the robot holds nothing, it ignores the lone wastes it abandoned itself
    (otherwise it would pick them up again immediately).
    """
    info = knowledge["map"].get(cell)
    if info is None:
        return 0
    n = info["wastes"].get(colour, 0)
    if holding == 0:
        n -= knowledge["abandoned"].get(cell, 0)
    return n


def nearest(knowledge, cells):
    pos = knowledge["pos"]
    return min(cells, key=lambda c: (manhattan(pos, c), c))


def explore(knowledge, cells):
    """Go to the least recently seen cell (never seen first), nearest first."""
    pos = knowledge["pos"]
    rng = knowledge["rng"]
    candidates = [c for c in cells if c != pos] or [pos]
    target = min(candidates, key=lambda c: (knowledge["map"].get(c, {}).get("seen", -1),
                                            manhattan(pos, c), rng.random()))
    return move_towards(knowledge, target)


# --------------------------------------------------------------------------- #
# Policies
# --------------------------------------------------------------------------- #
def deliberate_transformer_memory(k):
    """Green and yellow robots, model-based policy."""
    pos, carrying = k["pos"], k["carrying"]
    inp, out = k["input"], k["output"]
    holding = carrying.count(inp)

    # 1. Deliver the transformed waste to the eastern border of my zones.
    if out in carrying:
        if pos[0] == k["max_x"]:
            return {"type": "drop", "color": out}
        return move_towards(k, (k["max_x"], pos[1]))
    # 2. Transform as soon as possible.
    if holding >= 2:
        return {"type": "transform"}
    # 3. Pick up a waste lying on my cell.
    if len(carrying) < k["capacity"] and available(k, pos, inp, holding) > 0:
        return {"type": "pick", "color": inp}
    # 4. Go to the nearest known waste.
    targets = [c for c in k["map"] if allowed(k, c) and available(k, c, inp, holding) > 0]
    if targets:
        return move_towards(k, nearest(k, targets))
    # 5. Holding a lone waste for too long: leave it at the depot so that another
    #    robot holding a lone waste can complete the pair.
    if holding == 1 and k["step"] - k["last_progress"] >= k["patience"]:
        if pos == k["depot"]:
            return {"type": "drop", "color": inp, "lone": True}
        return move_towards(k, k["depot"])
    # 6. Nothing known: explore the cells where my input can appear.
    return explore(k, k["patrol"])


def deliberate_red_memory(k):
    """Red robot, model-based policy."""
    pos, carrying = k["pos"], k["carrying"]

    if RED in carrying:
        if k["disposal"] is not None:
            if pos == k["disposal"]:
                return {"type": "put_away"}
            return move_towards(k, k["disposal"])
        # Disposal cell not seen yet: it is on the easternmost column.
        east_column = [(k["width"] - 1, y) for y in range(k["height"])]
        return explore(k, east_column)
    if available(k, pos, RED, 0) > 0:
        return {"type": "pick", "color": RED}
    targets = [c for c in k["map"] if available(k, c, RED, 0) > 0]
    if targets:
        return move_towards(k, nearest(k, targets))
    return explore(k, k["patrol"])


def deliberate_reflex(k):
    """Simple reflex policy: rules on the current percept, random walk otherwise."""
    pos, carrying = k["pos"], k["carrying"]
    here = k["last_percepts"].get(pos, {"wastes": {}, "disposal": False})
    inp, out = k["input"], k["output"]

    if k["type"] == "red":
        if RED in carrying:
            if here["disposal"]:
                return {"type": "put_away"}
            for cell, content in k["last_percepts"].items():
                if content["disposal"]:
                    return move_towards(k, cell)
            if pos[0] < k["max_x"]:
                return {"type": "move", "direction": (1, 0)}
            return random_move(k)
        if here["wastes"].get(RED, 0) > 0:
            return {"type": "pick", "color": RED}
        return random_move(k)

    if out in carrying:
        if pos[0] == k["max_x"]:
            return {"type": "drop", "color": out}
        return {"type": "move", "direction": (1, 0)}
    if carrying.count(inp) >= 2:
        return {"type": "transform"}
    if len(carrying) < k["capacity"] and here["wastes"].get(inp, 0) > 0:
        return {"type": "pick", "color": inp}
    return random_move(k)


# --------------------------------------------------------------------------- #
# Robot classes
# --------------------------------------------------------------------------- #
class RobotAgent(mesa.Agent):
    """Common loop of the three robot types."""

    robot_type = None
    input_color = None
    output_color = None
    max_zone = None  # easternmost zone the robot may enter (1, 2 or 3)

    def __init__(self, model, policy="memory", patience=30):
        super().__init__(model)
        zone_width = model.zone_width
        max_x = self.max_zone * zone_width - 1
        self.knowledge = make_knowledge(
            robot_type=self.robot_type,
            input_color=self.input_color,
            output_color=self.output_color,
            max_x=max_x,
            patrol=self.patrol_cells(model.width, model.height, zone_width),
            depot=self.depot_cell(model.height, zone_width),
            width=model.width,
            height=model.height,
            capacity=model.capacity,
            policy=policy,
            patience=patience,
            rng=random.Random(model.random.random()),
        )
        self.percepts = None  # set by the model once the robot is placed

    # Hand-over convention (prior knowledge shared by design, no communication):
    # each robot drops its output on the eastern border column of its zones,
    # so the downstream robots only have to patrol that column.
    @staticmethod
    def patrol_cells(width, height, zone_width):
        raise NotImplementedError

    @staticmethod
    def depot_cell(height, zone_width):
        return (zone_width - 1, height // 2)

    def step_agent(self):
        update(self.knowledge, self.percepts)
        action = self.deliberate(self.knowledge)
        self.knowledge["last_action"] = action
        self.percepts = self.model.do(self, action)

    def step(self):
        self.step_agent()

    @staticmethod
    def deliberate(knowledge):
        raise NotImplementedError


class GreenAgent(RobotAgent):
    robot_type = "green"
    input_color = GREEN
    output_color = YELLOW
    max_zone = 1

    @staticmethod
    def patrol_cells(width, height, zone_width):
        return [(x, y) for x in range(zone_width) for y in range(height)]

    @staticmethod
    def deliberate(knowledge):
        if knowledge["policy"] == "reflex":
            return deliberate_reflex(knowledge)
        return deliberate_transformer_memory(knowledge)


class YellowAgent(RobotAgent):
    robot_type = "yellow"
    input_color = YELLOW
    output_color = RED
    max_zone = 2

    @staticmethod
    def patrol_cells(width, height, zone_width):
        return [(zone_width - 1, y) for y in range(height)]

    @staticmethod
    def deliberate(knowledge):
        if knowledge["policy"] == "reflex":
            return deliberate_reflex(knowledge)
        return deliberate_transformer_memory(knowledge)


class RedAgent(RobotAgent):
    robot_type = "red"
    input_color = RED
    output_color = None
    max_zone = 3

    @staticmethod
    def patrol_cells(width, height, zone_width):
        return [(2 * zone_width - 1, y) for y in range(height)]

    @staticmethod
    def depot_cell(height, zone_width):
        return None

    @staticmethod
    def deliberate(knowledge):
        if knowledge["policy"] == "reflex":
            return deliberate_reflex(knowledge)
        return deliberate_red_memory(knowledge)
