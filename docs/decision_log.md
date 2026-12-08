<!--
Group: 15
Created: 2026-12-08
Members: Kenzo Dubreuil
-->

# Decision log

| # | Date | Decision | Options considered | Why this option | Consequences / follow-up |
|---|---|---|---|---|---|
| D1 | 08/12 | Mesa 3.5 with `MultiGrid` and `SolaraViz` | Mesa `discrete_space`; plain Python + matplotlib | Same platform as the course labs; several robots and wastes may share a cell | Requires Python ≥ 3.12 |
| D2 | 08/12 | The model owns what each robot carries (`model.carried`) | inventory as a robot attribute | Keeps all ground truth in the environment; the robot only sees it through percepts | Prepares step 3 (the robot may be wrong about what it carries) |
| D3 | 08/12 | `deliberate` is a static method reading only `knowledge`; randomness from a generator stored in the knowledge | method reading `self` | Makes the brief's constraint checkable (test `test_deliberate_only_reads_its_argument`) | — |
| D4 | 08/12 | Percepts = own cell + 4 adjacent cells; zone given as a label | 8 neighbours; radioactivity value | Consistent with 4-neighbour moves; the label is what step 3 requires | — |
| D5 | 08/12 | Actions are dictionaries (`{"type": "move", "direction": (1, 0)}`) | strings, objects | Easy to log, to validate in `Model.do` and later to put in messages | — |
| D6 | 08/12 | Hand-over line: outputs dropped on the eastern border column of the robot's zones; downstream robots patrol that column | drop anywhere further east; random search | Coordination without communication, by a shared convention | Must be stated as prior knowledge in the report |
| D7 | 08/12 | Lone-waste depot at (7, 4) after `patience` steps without progress | do nothing (deadlock); random drop | Removes the deadlock of two robots each holding one waste | Costs up to `patience` steps; symmetric episodes observed (seed 3) → target for step 2 |
| D8 | 08/12 | Keep a `reflex` policy as the step-1 baseline | compare against nothing | A gain is only meaningful against a baseline | H1 tested on the 10 reference seeds |
