"""Run reproducible Wolf-Sheep experiments and save their observations."""

from __future__ import annotations

import json
import random
import subprocess
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import pandas as pd
from tqdm import tqdm

from model import WolfSheep, WolfSheepScenario
from parameters import EXPERIMENT_NAME, MAX_STEPS, NUMBER_OF_RUNS, RANDOM_SEED

OUTPUT_ROOT = Path(__file__).with_name("simulation_output")


def _git_commit() -> str | None:
    """Return the checked-out revision when this project is in a Git worktree."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def _git_worktree_dirty() -> bool | None:
    """Report whether tracked project files differ from the checked-out commit."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return bool(result.stdout.strip())


def _validate_experiment_id(experiment_id: str) -> None:
    if (
        not experiment_id
        or experiment_id.strip() != experiment_id
        or experiment_id in {".", ".."}
        or "/" in experiment_id
        or "\\" in experiment_id
    ):
        raise ValueError("experiment_id must be a non-empty folder name")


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
    progress_callback: Callable[[int], None] | None = None,
) -> pd.DataFrame:
    """Run one seeded simulation with optional scenario parameter overrides."""
    started = perf_counter()
    scenario = WolfSheepScenario(rng=seed, **(parameters or {}))
    model = WolfSheep(scenario=scenario)

    progress_interval = max(1, max_steps // 100)
    steps_completed = 0
    for _ in range(max_steps):
        if not model.running:
            break
        model.step()
        steps_completed += 1
        if progress_callback and steps_completed % progress_interval == 0:
            progress_callback(progress_interval)
    remaining_steps = steps_completed % progress_interval
    if progress_callback and remaining_steps:
        progress_callback(remaining_steps)

    data = model.datacollector.get_model_vars_dataframe().reset_index()
    data = data.rename(columns={data.columns[0]: "Step"})
    data.insert(0, "Configuration", configuration)
    data.insert(0, "Seed", seed)
    data.insert(0, "Run ID", run_id)
    for name, value in vars(scenario).items():
        data[f"param_{name}"] = value
    data["Run duration seconds"] = perf_counter() - started
    return data


def create_experiment_directory(
    output_root: Path = OUTPUT_ROOT,
    experiment_name: str | None = EXPERIMENT_NAME,
    experiment_id: str | None = None,
) -> Path:
    """Create a non-conflicting named or timestamped experiment directory.

    ``experiment_id`` is used verbatim for the standardized EXP-XX folders.
    Existing directories are never reused or overwritten.
    """
    if experiment_id is not None:
        _validate_experiment_id(experiment_id)
        experiment_dir = output_root / experiment_id
        if experiment_dir.exists():
            raise FileExistsError(f"Experiment output already exists: {experiment_dir}")
        (experiment_dir / "raw").mkdir(parents=True)
        (experiment_dir / "figures").mkdir()
        return experiment_dir

    if experiment_name is not None:
        if (
            not experiment_name
            or experiment_name.strip() != experiment_name
            or experiment_name in {".", ".."}
            or "/" in experiment_name
            or "\\" in experiment_name
        ):
            raise ValueError("experiment_name must be a non-empty folder name")
        directory_name = f"experiment_{experiment_name}"
    else:
        directory_name = (
            "experiment_"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        )

    experiment_dir = output_root / directory_name
    suffix = 1
    while experiment_dir.exists():
        experiment_dir = output_root / f"{directory_name}_{suffix:02d}"
        suffix += 1
    (experiment_dir / "raw").mkdir(parents=True)
    (experiment_dir / "figures").mkdir()
    return experiment_dir


def run_experiment(
    output_root: Path = OUTPUT_ROOT,
    number_of_runs: int = NUMBER_OF_RUNS,
    max_steps: int = MAX_STEPS,
    configurations: Mapping[str, Mapping[str, object]] | None = None,
    experiment_name: str | None = EXPERIMENT_NAME,
    experiment_id: str | None = None,
    master_seed: int = RANDOM_SEED,
    show_progress: bool = True,
) -> Path:
    """Compare named parameter overrides with the default baseline.

    Every configuration uses the same run seeds so outcomes can be compared
    with less variation from random initialization.
    """
    if number_of_runs <= 0:
        raise ValueError("number_of_runs must be positive")
    if max_steps < 0:
        raise ValueError("max_steps must be non-negative")
    if experiment_id is not None:
        _validate_experiment_id(experiment_id)
        if (output_root / experiment_id).exists():
            raise FileExistsError(
                f"Experiment output already exists: {output_root / experiment_id}"
            )

    configurations = configurations or {}
    default_parameters = vars(WolfSheepScenario())
    valid_parameters = set(default_parameters) - {"rng"}
    for name, parameters in configurations.items():
        if not name or name.strip() != name or name == "baseline":
            raise ValueError(
                "Configuration names must be non-empty, trimmed, and not 'baseline'"
            )
        unknown = set(parameters) - valid_parameters - {"max_steps"}
        if unknown:
            raise ValueError(
                f"Unknown parameters for configuration {name!r}: {sorted(unknown)}"
            )
        if "max_steps" in parameters and int(parameters["max_steps"]) < 0:
            raise ValueError(f"max_steps for configuration {name!r} must be non-negative")

    seeds = experiment_seeds(number_of_runs, master_seed)
    parameter_sets = {"baseline": {}, **configurations}
    frames = []
    total_steps = sum(
        int(parameters.get("max_steps", max_steps))
        for parameters in parameter_sets.values()
    ) * number_of_runs
    with tqdm(
        total=total_steps,
        desc="Experiment progress",
        unit="step",
        disable=not show_progress,
    ) as progress:
        for name, parameters in parameter_sets.items():
            run_max_steps = int(parameters.get("max_steps", max_steps))
            for run_id, seed in enumerate(seeds, start=1):
                steps_completed = 0

                def set_run_status() -> None:
                    progress.set_postfix_str(
                        f"config={name} | run={run_id}/{number_of_runs} | "
                        f"step={steps_completed}/{run_max_steps}",
                        refresh=False,
                    )

                set_run_status()

                def report_step_progress(step_count: int) -> None:
                    nonlocal steps_completed
                    steps_completed += step_count
                    set_run_status()
                    progress.update(step_count)

                frames.append(
                    run_one_simulation(
                        run_id,
                        seed,
                        parameters={
                            key: value
                            for key, value in parameters.items()
                            if key != "max_steps"
                        },
                        configuration=name,
                        max_steps=run_max_steps,
                        progress_callback=(
                            report_step_progress if show_progress else None
                        ),
                    )
                )
                progress.update(run_max_steps - steps_completed)

    results = pd.concat(frames, ignore_index=True)
    experiment_dir = create_experiment_directory(
        output_root, experiment_name, experiment_id
    )
    results.to_csv(experiment_dir / "raw" / "simulation_results.csv", index=False)

    baseline = dict(default_parameters)
    baseline["rng"] = "per-run seed (see Seed column)"
    metadata = {
        "experiment_id": experiment_id,
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(),
        "git_worktree_dirty": _git_worktree_dirty(),
        "simulation_version": "BSP5 working tree",
        "number_of_runs": number_of_runs,
        "max_steps": max_steps,
        "master_seed": master_seed,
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
    parser.add_argument(
        "--experiment-id",
        help="Save under this exact ID folder (for example EXP-02_grass_regrowth)",
    )
    parser.add_argument(
        "--master-seed", type=int, default=RANDOM_SEED,
        help="Seed used to generate and record the per-run seed list",
    )
    parser.add_argument(
        "--max-steps", type=int, default=MAX_STEPS,
        help="Maximum steps per run (default: %(default)s); a config may override this per configuration",
    )
    args = parser.parse_args()
    configurations = (
        json.loads(args.config_file.read_text(encoding="utf-8-sig"))
        if args.config_file
        else None
    )
    experiment_dir = run_experiment(
        configurations=configurations,
        experiment_id=args.experiment_id,
        master_seed=args.master_seed,
        max_steps=args.max_steps,
    )
    print(f"Experiment results and figures saved to {experiment_dir}")


if __name__ == "__main__":
    main()
