# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Launch the simulation without visualisation.

    python run.py                          # one run, reference configuration, seed 0
    python run.py --seed 3 --policy reflex # one run with another seed / policy
    python run.py --experiment step1       # 10 seeds x 2 policies -> results/ (CSV + figures)
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from mesa.batchrunner import batch_run  # noqa: E402

from model import RobotMission  # noqa: E402

RESULTS = Path(__file__).parent / "results"
SEEDS = range(10)          # the ten reference seeds (brief, Section 1.5)
MAX_STEPS = 2000

# Colours follow the entity (the waste colour); validated for colour-blind separation.
COLOURS = {"green": "#2E9E5B", "yellow": "#D4A017", "red": "#C8402F", "stored": "#3F5BA9"}
POLICY_COLOURS = {"memory": "#3F5BA9", "reflex": "#C8402F"}
TEXT = "#333333"
GRID = "#E6E6E6"


def single_run(seed, policy):
    model = RobotMission(seed=seed, policy=policy)
    while model.running:
        model.step()
    status = (f"completed in {model.completion_step} steps" if model.completion_step
              else f"NOT completed after {model.steps} steps")
    print(f"seed={seed} policy={policy}: {status}")
    print(f"  stored={model.stored}  remaining wastes={model.remaining_wastes()}")
    print(f"  actions={dict(model.action_counts)}")
    print(f"  failed actions={dict(model.failed_counts)}")


def run_step1_experiment():
    RESULTS.mkdir(exist_ok=True)
    raw = batch_run(RobotMission, parameters={"policy": ["memory", "reflex"]}, rng=list(SEEDS),
                    max_steps=MAX_STEPS, data_collection_period=1, number_processes=1,
                    display_progress=False)
    df = pd.DataFrame(raw)

    # Each run stops when the mission is completed: carry its last state forward
    # so that the ten runs can be averaged step by step.
    series = []
    for (policy, seed), run in df.groupby(["policy", "seed"]):
        run = run.set_index("Step").reindex(range(MAX_STEPS + 1)).ffill()
        run["policy"], run["seed"] = policy, seed
        series.append(run.reset_index().rename(columns={"index": "Step"}))
    ts = pd.concat(series, ignore_index=True)
    ts.to_csv(RESULTS / "step1_timeseries.csv", index=False)

    last = df.sort_values("Step").groupby(["policy", "seed"]).tail(1)
    summary = pd.DataFrame({
        "policy": last["policy"],
        "seed": last["seed"],
        "completed": last["remaining_wastes"] == 0,
        "steps": last["Step"],
        "stored": last["stored"],
        "moves": last["moves"],
        "failed_actions": last["failed_actions"],
        "lone_drops": last["lone_drops"],
    }).sort_values(["policy", "seed"])
    summary.to_csv(RESULTS / "step1_summary.csv", index=False)

    agg = summary.groupby("policy").agg(
        runs=("seed", "count"), completed=("completed", "sum"),
        steps_mean=("steps", "mean"), steps_std=("steps", "std"),
        steps_min=("steps", "min"), steps_max=("steps", "max"),
        moves_mean=("moves", "mean"), failed_mean=("failed_actions", "mean"),
        lone_drops_mean=("lone_drops", "mean"))
    print(agg.round(1).to_string())
    agg.round(2).to_csv(RESULTS / "step1_aggregate.csv")

    plot_stored(ts)
    plot_memory_composition(ts, summary)
    plot_completion(summary)
    print(f"Figures and CSV written to {RESULTS}/")


def _style(ax, xlabel, ylabel):
    ax.set_xlabel(xlabel, color=TEXT)
    ax.set_ylabel(ylabel, color=TEXT)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#BBBBBB")
    ax.tick_params(colors=TEXT)


def plot_stored(ts):
    """Wastes stored over time, mean and min-max band over the 10 seeds, per policy."""
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for policy, colour in POLICY_COLOURS.items():
        g = ts[ts["policy"] == policy].groupby("Step")["stored"]
        mean, lo, hi = g.mean(), g.min(), g.max()
        ax.fill_between(mean.index, lo, hi, color=colour, alpha=0.15, linewidth=0)
        ax.plot(mean.index, mean, color=colour, linewidth=2, label=f"{policy} (mean, min-max band)")
        ax.annotate(f"{policy}: {mean.iloc[-1]:.1f}", (mean.index[-1], mean.iloc[-1]),
                    xytext=(-4, 6), textcoords="offset points", ha="right", color=TEXT)
    ax.set_xlim(0, MAX_STEPS)
    ax.set_ylim(0, 3.3)
    ax.set_yticks([0, 1, 2, 3])
    _style(ax, "step", "red wastes stored")
    ax.set_title("Step 1 - wastes stored over time (10 seeds, reference configuration)",
                 color=TEXT, loc="left", fontsize=11)
    ax.legend(frameon=False, loc="center right")
    fig.tight_layout()
    fig.savefig(RESULTS / "step1_stored_over_time.png", dpi=150)
    plt.close(fig)


def plot_memory_composition(ts, summary):
    """Memory policy: wastes on the grid by colour, and stored wastes, over time."""
    horizon = int(summary[summary["policy"] == "memory"]["steps"].max()) + 10
    sub = ts[(ts["policy"] == "memory") & (ts["Step"] <= horizon)].groupby("Step")
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for column, key, label in (("green_on_grid", "green", "green on grid"),
                               ("yellow_on_grid", "yellow", "yellow on grid"),
                               ("red_on_grid", "red", "red on grid"),
                               ("stored", "stored", "stored")):
        mean = sub[column].mean()
        ax.plot(mean.index, mean, color=COLOURS[key], linewidth=2, label=label)
    ax.set_xlim(0, horizon)
    _style(ax, "step", "number of wastes (mean over 10 seeds)")
    ax.set_title("Step 1 - memory policy: where the wastes are over time",
                 color=TEXT, loc="left", fontsize=11)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(RESULTS / "step1_memory_composition.png", dpi=150)
    plt.close(fig)


def plot_completion(summary):
    """Steps needed to complete the mission, one mark per seed (log scale)."""
    fig, ax = plt.subplots(figsize=(8, 3.2))
    labels = []
    for i, policy in enumerate(("memory", "reflex")):
        sub = summary[summary["policy"] == policy].reset_index(drop=True)
        jitter = [((k % 5) - 2) * 0.06 for k in range(len(sub))]
        for k, row in sub.iterrows():
            y = i + jitter[k]
            if row["completed"]:
                ax.scatter(row["steps"], y, s=60, color=POLICY_COLOURS[policy],
                           edgecolor="white", linewidth=2, zorder=3)
            else:
                ax.scatter(MAX_STEPS, y, s=60, marker="x", color=POLICY_COLOURS[policy],
                           linewidth=2, zorder=3)
        labels.append(f"{policy}\n{int(sub['completed'].sum())}/{len(sub)} completed")
    ax.set_xscale("log")
    ax.set_xlim(50, 3000)
    ax.set_xticks([50, 100, 200, 500, 1000, 2000])
    ax.set_xticklabels(["50", "100", "200", "500", "1000", "2000"])
    ax.minorticks_off()
    ax.set_yticks([0, 1])
    ax.set_yticklabels(labels)
    ax.set_ylim(-0.6, 1.6)
    _style(ax, "steps to store all wastes (log scale; x = not completed within 2000 steps)", "")
    ax.set_title("Step 1 - time to complete the mission, one mark per seed",
                 color=TEXT, loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(RESULTS / "step1_completion.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--policy", choices=["memory", "reflex"], default="memory")
    parser.add_argument("--experiment", choices=["step1"])
    args = parser.parse_args()
    if args.experiment == "step1":
        run_step1_experiment()
    else:
        single_run(args.seed, args.policy)
