<!--
Group: 15
Created: 2026-12-08
Members: Kenzo Dubreuil
-->

# Experiment log

## E1 — Step 1: reflex vs model-based robots (08/12/2026)

- **Question.** Can robots without communication complete the whole chain from local decisions?
- **Hypothesis H1.** Model-based robots (memory + hand-over line + lone-waste depot) complete the
  mission on every reference seed, much faster than simple reflex robots, which can deadlock.
- **What changed.** First complete implementation; two policies (`reflex`, `memory`).
- **Parameters.** Reference configuration; `patience = 30`; seeds 0–9; 2000 steps max.
- **Command.** `python run.py --experiment step1` → `results/step1_*.csv`, `results/step1_*.png`.
- **Results.** memory: 10/10 completed, 111.4 ± 20.9 steps (95–156), ~1 failed action per run.
  reflex: 2/10 completed (801 and 938 steps).
- **Unexpected behaviours.** Reflex deadlocks: two robots of the same type each holding one
  waste (7/8 failures). Memory: symmetric depot episode in seed 3 (both green robots drop, then
  both pick again), costing ~40 steps.
- **Interpretation and limits.** H1 supported. The variance of the memory policy comes from the
  depot mechanism, whose cost is driven by `patience` (not tuned).
- **Decision.** Keep the memory policy as the step-1 system. Next: sweep `patience`; step 2
  communication to pair lone wastes directly.
