<!--
Group: 15
Created: 2026-12-08
Members: Kenzo Dubreuil
-->

# Self-organisation of robots in a hostile environment — Group 15

Multi-Agent Systems project, MSc Artificial Intelligence, CentraleSupélec, 2026–2027.
Group 15 — Kenzo Dubreuil (individual project).

**Status (08/12/2026):** step 1 implemented and measured (agents without communication).
Steps 2–4 are designed below and not implemented yet.

---

## 1. The mission

A fleet of robots must collect radioactive waste, transform it and bring it to a disposal
cell. The grid is split into three zones of increasing radioactivity, west to east:

| Zone | Radioactivity | Who may enter |
|---|---|---|
| z1 | low (0–0.33) | green, yellow, red robots |
| z2 | medium (0.33–0.66) | yellow, red robots |
| z3 | high (0.66–1) | red robot |

The transformation chain: **2 green → 1 yellow** (green robot), **2 yellow → 1 red**
(yellow robot), **1 red → stored** in the disposal cell (red robot). Each robot can only carry
its output as far as its own eastern border, so the mission cannot be completed without
**hand-overs** between robot types.

## 2. Quick start

Requires **Python ≥ 3.12** (Mesa 3.5).

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

solara run server.py               # interactive visualisation -> http://localhost:8765
python run.py                      # one run (seed 0), summary in the terminal
python run.py --seed 3 --policy reflex
python run.py --experiment step1   # 10 seeds x 2 policies -> results/ (CSV + figures), ~10 s
python -m pytest -q                # tests of the constraints of the brief
```

In the visualisation: choose the parameters in the left panel, then *Reset*, *Step* or *Play*.

## 3. Repository structure

```
15_robot_mission_MAS2027/
├── objects.py        passive agents: RadioactivityAgent, WasteDisposalZone, WasteAgent
├── agents.py         GreenAgent, YellowAgent, RedAgent: knowledge, update, deliberate
├── model.py          RobotMission: grid, ground truth, Model.do (feasibility + effects), metrics
├── run.py            runs without visualisation and batch experiments (mesa batch_run)
├── server.py         SolaraViz visualisation
├── tests/            pytest checks of the brief's constraints
├── results/          CSV and figures produced by run.py
└── docs/             decision log and experiment log
```

## 4. Architecture

```mermaid
flowchart LR
    subgraph Robot["Robot agent (encapsulated)"]
        K["self.knowledge<br/>map of seen cells, carried wastes,<br/>abandoned wastes, last progress"]
        U["update(knowledge, percepts)"]
        D["deliberate(knowledge)<br/>pure function"]
        U --> K --> D
    end
    subgraph Model["RobotMission (environment)"]
        G["Ground truth<br/>grid, wastes, what each robot carries"]
        DO["Model.do(robot, action)<br/>1. is the action feasible?<br/>2. apply its effects<br/>3. return percepts"]
        DO --> G
    end
    D -- "action (dict)" --> DO
    DO -- "percepts (dict): own cell + 4 neighbours" --> U
```

The loop of every robot, as required by the brief:

```python
def step_agent(self):
    update(self.knowledge, self.percepts)
    action = self.deliberate(self.knowledge)
    self.percepts = self.model.do(self, action)
```

Three design rules, enforced in the code and checked by the tests:

1. **The environment owns the truth.** Only `Model.do` changes the grid. What a robot
   physically carries is stored in the model (`model.carried`), not in the robot.
2. **A robot only proposes.** `Model.do` checks every action against its preconditions; an
   infeasible action is rejected and counted as a failed action — the robot may believe an
   action is feasible and be wrong (e.g. another robot picked the waste first).
3. **`deliberate` only reads its argument.** It is a static method; its only source of
   randomness is the robot's own generator stored in the knowledge. A test calls it on a
   knowledge dictionary detached from any model.

## 5. The model as a planning problem

| Element | In this model |
|---|---|
| Initial state | 12 green wastes at random in z1; 2 green, 2 yellow, 1 red robot at random in their home zone; disposal cell at (23, 4) |
| Goal | every waste stored (12 green → 6 yellow → 3 red → 3 stored) |
| Termination | goal reached, or 2000 steps |

| Action | Preconditions (checked by `Model.do`) | Effects |
|---|---|---|
| `move(direction)` | one of the 4 adjacent cells, inside the grid, inside the zones the robot may enter | robot moves one cell |
| `pick(colour)` | colour = robot's input colour; such a waste is on the robot's cell; robot carries < 2 wastes | waste leaves the grid, robot carries it |
| `transform` | robot carries 2 wastes of its input colour (green or yellow robot) | the 2 wastes disappear, robot carries 1 waste of the next colour |
| `drop(colour)` | robot carries a waste of that colour | waste placed on the robot's cell |
| `put_away` | red robot, on the disposal cell, carrying a red waste | waste removed, `stored += 1` |
| `wait` | — | nothing |

**Percepts** (dictionary returned by `Model.do`): step, own position, zone label of the own
cell (`low` / `medium` / `high`, never the radioactivity value), what the robot carries,
whether its last action succeeded, and for its own cell and the 4 adjacent cells: the wastes
by colour, the other robots, the zone label and whether it is the disposal cell.

**Reference configuration** (brief, Section 1.5): grid 24 × 8, three zones of 8 columns,
disposal cell in the easternmost column, middle row (y = 4), 12 green wastes, 2/2/1 robots,
capacity 2, 4-neighbour moves, shared cells allowed, random activation order redrawn at
every step (`shuffle_do`), 2000 steps max, seeds 0–9.
Choices not fixed by the brief: robots start at a random cell of their home zone (z1, z2,
z3); "adjacent tiles" = the 4 von Neumann neighbours, consistent with the moves.

## 6. The robots (step 1: no communication)

Two policies, selectable with the `policy` parameter, so that step 1 has a baseline:

**`reflex` — simple reflex agent (baseline).** Condition–action rules on the current percept
only: transform if possible, deliver the output eastwards, pick up an input waste on the cell,
otherwise move at random. No memory.

**`memory` — model-based agent.** Keeps a map of every cell it has seen (contents + time
seen). Priorities, evaluated in this order:

1. carrying its output → walk east to the border column of its zones and drop it there;
2. carrying 2 input wastes → transform;
3. an input waste on its cell → pick it up;
4. input wastes known elsewhere → go to the nearest one;
5. holding a single input waste and no progress for `patience` steps → take it to a fixed
   **depot cell** (7, 4) and leave it there (see below);
6. otherwise → explore the cells where its input can appear, least recently seen first.

Two conventions replace communication in step 1. They are shared prior knowledge, given to
all robots by design:

- **Hand-over line.** Every robot drops its output on the eastern border column of its zones
  (x = 7 for green robots, x = 15 for yellow robots). Downstream robots therefore only patrol
  that column: yellow robots patrol x = 7, the red robot patrols x = 15.
- **Lone-waste depot.** With 2 robots of a type, each can end up holding one waste with no
  second one left to find: a deadlock. After `patience` steps without progress, a robot holding
  a lone waste leaves it at the depot cell; a robot that arrives there with a lone waste picks it
  up and completes the pair. A robot ignores the lone wastes it left itself when it holds nothing.

## 7. Hypotheses and metrics

| Stage | Question | Hypothesis | Main metrics |
|---|---|---|---|
| 1 | Can local decisions without communication complete the chain? | **H1** a model-based agent (memory + hand-over conventions) completes the mission on all reference seeds and much faster than a simple reflex agent, which can deadlock | steps to completion, completion rate, moves, failed actions |
| 2 | Does communication improve coordination? | **H2** messages ("waste dropped at …", "I hold a lone waste", "I am going to …") reduce the time to completion, mainly by removing the lone-waste waiting time and duplicated targets — at the cost of messages | steps to completion, messages exchanged, failed picks (conflicts), idle/wasted steps |
| 3 | How does the system degrade under noise? | **H3** with noisy perception, step-2 agents that trust every percept degrade sharply as noise grows; agents with Bayesian beliefs degrade gracefully | steps vs noise level, failed/wasted actions, messages, belief accuracy and calibration (ECE) |
| 4 | Does a strategic layer help? | **H4** a symbolic supervisor already captures most of the gain of a supervisor; an LLM adds cost and variance more than performance on this small allocation problem | the above + rejected-directive rate, LLM calls, tokens, latency |

Protocol for every comparison: the 10 reference seeds (0–9), the same seeds for every
condition (paired comparison), mean, standard deviation, min–max and 95 % confidence interval
of the mean; runs that do not finish within 2000 steps are reported as *not completed*, not
averaged away.

## 8. Step 1 results

`python run.py --experiment step1` (10 seeds × 2 policies, reference configuration).

| Policy | Completed | Steps to completion | Moves | Failed actions | Lone-waste drops |
|---|---|---|---|---|---|
| memory | **10 / 10** | mean 111.4, sd 20.9, min 95, max 156 (95 % CI of the mean: 96–126) | 512 | 1.0 | 1.0 |
| reflex | 2 / 10 | 801 and 938 for the two completed runs | 8 832 | 0 | 0 |

![stored over time](results/step1_stored_over_time.png)
![completion](results/step1_completion.png)
![memory composition](results/step1_memory_composition.png)

**H1 is supported.** The model-based robots finish every reference run in about 100 steps.
The reflex robots finish only 2 runs out of 10 within 2000 steps.

What the traces show:

- **Reflex failures are mostly deadlocks, not slowness.** In 7 of the 8 failed runs, at step
  2000 two robots of the same type each hold a single waste and no waste of that colour is left
  anywhere (both green robots in 5 runs, both yellow robots in 2 runs): neither can ever
  transform. In the 8th run (seed 3), two red wastes wait on column 15 while the red robot
  random-walks elsewhere. Without memory, no robot can know that the waste it waits for will
  never come.
- **The slowest memory runs are the ones that needed the lone-waste depot** (seed 3: 156 steps,
  5 depot drops; seed 9: 144 steps, 3 drops; all the others ≤ 108 steps). In seed 3 both green
  robots reached the depot at the same time, both dropped their waste, then both picked one up
  again: a symmetric situation that cost one more `patience` period (~40 steps). Breaking that
  symmetry is exactly what communication should do in step 2.
- **Failed actions (~1 per run) are pick conflicts:** two robots on the same cell target the
  same waste; the first activated takes it and the model rejects the second pick.

## 9. Next steps (design, not implemented yet)

- **Step 2 — communication.** Structured messages (sender, receiver, type, content, timestamp)
  through a mailbox owned by the model. Planned messages: green → yellow "yellow waste dropped
  at (7, y)"; yellow → red "red waste dropped at (15, y)"; between same-type robots "I hold a
  lone waste at (x, y)" (pairing without waiting `patience` steps, with a deterministic
  tie-break on the robot id) and "I am going to (x, y)" (no duplicated targets). Compared with
  step 1 on the same seeds; messages counted.
- **Step 3 — uncertainty.** Noisy perception (mandatory source) scaled by the radioactivity of
  the cell; knowledge becomes a probability distribution over {empty, green, yellow, red} per
  cell, updated by a Bayes filter with the sensor model of the brief and a decay towards the
  prior; expected-utility decision rule; re-observation actions; calibration diagrams.
- **Step 4 — supervisor.** Mock, symbolic and LLM supervisors behind one interface, emitting a
  validated directive (schema + feasibility checks in code, fallback on rejection, cache).
  To be discussed: whether an LLM supervisor is realistic here, as suggested in the course.

## 10. Known limitations

- The hand-over line and the depot are conventions given to the robots at design time; they
  are a form of coordination without communication and are documented as such.
- Robots know the size of the map and the column where their zones end (not the contents).
- The `patience` value (30) has not been tuned yet; it directly drives the slowest runs.

## 11. Project organisation

- Individual project (group 15). Decisions and experiments are logged in
  [`docs/decision_log.md`](docs/decision_log.md) and [`docs/experiment_log.md`](docs/experiment_log.md).
- AI tools used and how their outputs were checked: *to be completed.*
