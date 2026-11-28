"""Run reproducible Wolf-Sheep experiments and save their observations."""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

import pandas as pd

from model import WolfSheep, WolfSheepScenario
from parameters import RANDOM_SEED

NUMBER_OF_RUNS = 30
MAX_STEPS = 5000
OUTPUT_ROOT = Path(__file__).with_name("simulation_output")


def experiment_seeds(
    number_of_runs: int = NUMBER_OF_RUNS, master_seed: int = RANDOM_SEED
) -> list[int]:
    """Return a deterministic list of distinct seeds for an experiment."""
    generator = random.Random(master_seed)
    return generator.sample(range(1, 2**31 - 1), number_of_runs)


def run_one_simulation(
    run_id: int,
    seed: int,
    parameters: Mapping[str, object] | None = None,
    configuration: str = "baseline",
    max_steps: int = MAX_STEPS,
) -> pd.DataFrame:
    """Run one seeded simulation with optional scenario parameter overrides."""
    scenario = WolfSheepScenario(rng=seed, **(parameters or {}))
    model = WolfSheep(scenario=scenario)

    for _ in range(max_steps):
        if not model.running:
            break
        model.step()

    data = model.datacollector.get_model_vars_dataframe().reset_index()
    data = data.rename(columns={data.columns[0]: "Step"})
    data.insert(0, "Configuration", configuration)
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
    configurations: Mapping[str, Mapping[str, object]] | None = None,
) -> Path:
    """Compare named parameter overrides with the default baseline.

    Every configuration uses the same run seeds so outcomes can be compared
    with less variation from random initialization.
    """
    if number_of_runs <= 0:
        raise ValueError("number_of_runs must be positive")
    if max_steps < 0:
        raise ValueError("max_steps must be non-negative")

    configurations = configurations or {}
    default_parameters = vars(WolfSheepScenario())
    valid_parameters = set(default_parameters) - {"rng"}
    for name, parameters in configurations.items():
        if not name or name.strip() != name or name == "baseline":
            raise ValueError(
                "Configuration names must be non-empty, trimmed, and not 'baseline'"
            )
        unknown = set(parameters) - valid_parameters
        if unknown:
            raise ValueError(
                f"Unknown parameters for configuration {name!r}: {sorted(unknown)}"
            )

    seeds = experiment_seeds(number_of_runs)
    parameter_sets = {"baseline": {}, **configurations}
    frames = [
        run_one_simulation(
            run_id,
            seed,
            parameters=parameters,
            configuration=name,
            max_steps=max_steps,
        )
        for name, parameters in parameter_sets.items()
        for run_id, seed in enumerate(seeds, 1)
    ]
    results = pd.concat(frames, ignore_index=True)
    experiment_dir = create_experiment_directory(output_root)
    results.to_csv(experiment_dir / "raw" / "simulation_results.csv", index=False)

    baseline = dict(default_parameters)
    baseline["rng"] = "per-run seed (see Seed column)"
    metadata = {
        "number_of_runs": number_of_runs,
        "max_steps": max_steps,
        "master_seed": RANDOM_SEED,
        "seeds": seeds,
        "parameters": baseline,
        "configurations": {
            name: dict(parameters) for name, parameters in parameter_sets.items()
        },
        "data_file": "raw/simulation_results.csv",
    }
    (experiment_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    from plot_results import generate_all_plots

    generate_all_plots(experiment_dir)
    return experiment_dir


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config-file",
        type=Path,
        help=(
            "JSON object mapping configuration names to parameter overrides; "
            "the default parameter set is always run as 'baseline'"
        ),
    )
    args = parser.parse_args()
    configurations = (
        json.loads(args.config_file.read_text(encoding="utf-8"))
        if args.config_file
        else None
    )
    experiment_dir = run_experiment(configurations=configurations)
    print(f"Experiment results and figures saved to {experiment_dir}")


if __name__ == "__main__":
    main()
