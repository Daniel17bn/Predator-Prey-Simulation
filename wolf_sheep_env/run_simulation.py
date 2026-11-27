"""Run reproducible Wolf-Sheep experiments and save their observations."""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from model import WolfSheep, WolfSheepScenario
from parameters import RANDOM_SEED

NUMBER_OF_RUNS = 30
MAX_STEPS = 3000
OUTPUT_ROOT = Path(__file__).with_name("simulation_output")


def experiment_seeds(
    number_of_runs: int = NUMBER_OF_RUNS, master_seed: int = RANDOM_SEED
) -> list[int]:
    """Return a deterministic list of distinct seeds for an experiment."""
    generator = random.Random(master_seed)
    return generator.sample(range(1, 2**31 - 1), number_of_runs)


def run_one_simulation(run_id: int, seed: int) -> pd.DataFrame:
    """Run one newly initialized model and return its collected observations."""
    scenario = WolfSheepScenario(rng=seed)
    model = WolfSheep(scenario=scenario)

    for _ in range(MAX_STEPS):
        if not model.running:
            break
        model.step()

    data = model.datacollector.get_model_vars_dataframe().reset_index()
    data = data.rename(columns={data.columns[0]: "Step"})
    data.insert(0, "Seed", seed)
    data.insert(0, "Run ID", run_id)
    for name, value in vars(scenario).items():
        data[f"param_{name}"] = value
    return data


def create_experiment_directory(output_root: Path = OUTPUT_ROOT) -> Path:
    """Create a non-conflicting timestamped experiment directory."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    experiment_dir = output_root / f"experiment_{timestamp}"
    suffix = 1
    while experiment_dir.exists():
        experiment_dir = output_root / f"experiment_{timestamp}_{suffix:02d}"
        suffix += 1
    (experiment_dir / "raw").mkdir(parents=True)
    (experiment_dir / "figures").mkdir()
    return experiment_dir


def run_experiment(
    output_root: Path = OUTPUT_ROOT,
    number_of_runs: int = NUMBER_OF_RUNS,
    max_steps: int = MAX_STEPS,
) -> Path:
    """Execute all independent runs, save data and generate figures."""
    if max_steps < 0:
        raise ValueError("max_steps must be non-negative")

    global MAX_STEPS
    original_max_steps = MAX_STEPS
    MAX_STEPS = max_steps
    try:
        seeds = experiment_seeds(number_of_runs)
        experiment_dir = create_experiment_directory(output_root)
        frames = [run_one_simulation(run_id, seed) for run_id, seed in enumerate(seeds, 1)]
        results = pd.concat(frames, ignore_index=True)
        results.to_csv(experiment_dir / "raw" / "simulation_results.csv", index=False)

        scenario = vars(WolfSheepScenario())
        scenario["rng"] = "per-run seed (see Seed column)"
        metadata = {
            "number_of_runs": number_of_runs,
            "max_steps": max_steps,
            "master_seed": RANDOM_SEED,
            "seeds": seeds,
            "parameters": scenario,
            "data_file": "raw/simulation_results.csv",
        }
        (experiment_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )
    finally:
        MAX_STEPS = original_max_steps

    from plot_results import generate_all_plots

    generate_all_plots(experiment_dir)
    return experiment_dir


def main() -> None:
    experiment_dir = run_experiment()
    print(f"Experiment results and figures saved to {experiment_dir}")


if __name__ == "__main__":
    main()
