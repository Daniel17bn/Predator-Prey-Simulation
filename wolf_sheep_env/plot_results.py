"""Headless statistical analysis and plotting for saved simulation results."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SPECIES_COLORS = {"Sheep": "#0072B2", "Wolves": "#D55E00", "Grass": "#009E73"}
REQUIRED_COLUMNS = {"Run ID", "Seed", "Step"}


def load_results(experiment_dir: Path) -> pd.DataFrame:
    """Load a saved experiment and validate its identifying columns."""
    data_file = experiment_dir / "raw" / "simulation_results.csv"
    if not data_file.exists():
        raise FileNotFoundError(f"Simulation results not found: {data_file}")
    data = pd.read_csv(data_file)
    missing = REQUIRED_COLUMNS - set(data.columns)
    if missing:
        raise ValueError(f"Simulation results are missing columns: {sorted(missing)}")
    return data.sort_values(["Run ID", "Step"])


def mean_confidence_interval(
    data: pd.DataFrame, column: str
) -> pd.DataFrame:
    """Calculate mean, standard deviation and a 95% CI across runs per step."""
    if column not in data:
        raise ValueError(f"Metric column not found: {column}")
    grouped = data.groupby("Step")[column]
    summary = grouped.agg(["mean", "std", "count", "min", "max"]).reset_index()
    summary["ci95"] = 1.96 * summary["std"].fillna(0) / np.sqrt(summary["count"])
    return summary


def extinction_summary(data: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return extinction status, time and right-censoring for every run."""
    if column not in data:
        raise ValueError(f"Metric column not found: {column}")
    rows = []
    for run_id, run in data.groupby("Run ID", sort=True):
        zeroes = run.loc[run[column] <= 0, "Step"]
        rows.append(
            {
                "Run ID": run_id,
                "extinct": not zeroes.empty,
                "extinction_time": zeroes.iloc[0] if not zeroes.empty else np.nan,
                "last_step": run["Step"].max(),
            }
        )
    return pd.DataFrame(rows)


def population_persistence(
    data: pd.DataFrame, column: str, threshold: float = 1
) -> pd.DataFrame:
    """Return the last step on which each population exceeds a threshold."""
    if column not in data:
        raise ValueError(f"Metric column not found: {column}")
    rows = []
    for run_id, run in data.groupby("Run ID", sort=True):
        above = run.loc[run[column] > threshold, "Step"]
        rows.append(
            {
                "Run ID": run_id,
                "threshold": threshold,
                "last_step_above_threshold": above.max() if not above.empty else np.nan,
                "ever_above_threshold": not above.empty,
            }
        )
    return pd.DataFrame(rows)


def _metric_columns(data: pd.DataFrame, names: list[str]) -> list[str]:
    return [name for name in names if name in data.columns]


def _save(figure: plt.Figure, directory: Path, filename: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(directory / f"{filename}.png", dpi=300)
    plt.close(figure)


def _individual_and_mean_plot(
    data: pd.DataFrame, column: str, title: str, directory: Path, filename: str
) -> None:
    summary = mean_confidence_interval(data, column)
    figure, axis = plt.subplots()
    for _, run in data.groupby("Run ID"):
        axis.plot(run["Step"], run[column], color=SPECIES_COLORS.get(column, "#333333"), alpha=0.18)
    axis.plot(summary["Step"], summary["mean"], color=SPECIES_COLORS.get(column, "#333333"), label=f"Mean {column}")
    axis.fill_between(
        summary["Step"], summary["mean"] - summary["ci95"],
        summary["mean"] + summary["ci95"], color=SPECIES_COLORS.get(column, "#333333"),
        alpha=0.2, label="95% CI",
    )
    axis.set(title=title, xlabel="Timestep", ylabel=column)
    axis.legend()
    _save(figure, directory, filename)


def _plot_population(data: pd.DataFrame, figures: Path) -> None:
    population = figures / "population"
    for column in _metric_columns(data, ["Sheep", "Wolves", "Grass"]):
        _individual_and_mean_plot(
            data, column, f"{column} trajectories", population,
            f"{column.lower()}_individual_and_mean_trajectories",
        )

    available = _metric_columns(data, ["Sheep", "Wolves"])
    if len(available) == 2:
        figure, axis = plt.subplots()
        for column in available:
            summary = mean_confidence_interval(data, column)
            axis.plot(summary["Step"], summary["mean"], color=SPECIES_COLORS[column], label=column)
            axis.fill_between(
                summary["Step"], summary["mean"] - summary["ci95"],
                summary["mean"] + summary["ci95"], color=SPECIES_COLORS[column], alpha=0.15,
            )
        axis.set(title="Mean population dynamics (95% CI)", xlabel="Timestep", ylabel="Population")
        axis.legend()
        _save(figure, population, "mean_population_trajectories")

        figure, axis = plt.subplots()
        for _, run in data.groupby("Run ID"):
            axis.plot(run["Sheep"], run["Wolves"], alpha=0.25)
        axis.set(title="Predator-prey phase space", xlabel="Sheep population", ylabel="Wolf population")
        _save(figure, population, "predator_prey_phase_space")

        figure, axes = plt.subplots(1, 2, figsize=(11, 4))
        for axis, column in zip(axes, available):
            for _, run in data.groupby("Run ID"):
                axis.plot(run["Step"], run[column].diff(), alpha=0.2)
            axis.set(title=f"{column} fluctuations", xlabel="Timestep", ylabel="Change per step")
        _save(figure, population, "population_fluctuations")


def _plot_environment(data: pd.DataFrame, figures: Path) -> None:
    environment = figures / "environment"
    if "Grass" in data:
        _individual_and_mean_plot(data, "Grass", "Grass availability", environment, "grass_availability")
    for population in _metric_columns(data, ["Sheep", "Wolves"]):
        if "Grass" not in data:
            continue
        figure, axis = plt.subplots()
        for _, run in data.groupby("Run ID"):
            axis.scatter(run["Grass"], run[population], s=3, alpha=0.15)
        axis.set(title=f"{population} versus grass availability", xlabel="Grass", ylabel=population)
        _save(figure, environment, f"{population.lower()}_vs_grass")


def _plot_stability(data: pd.DataFrame, figures: Path) -> None:
    stability = figures / "stability"
    columns = _metric_columns(data, ["Sheep", "Wolves", "Grass"])
    if not columns:
        return
    per_run = data.groupby("Run ID")[columns].agg(["mean", "std", "min", "max"])
    figure, axis = plt.subplots()
    axis.boxplot(
        [per_run[(column, "mean")].dropna() for column in columns],
        tick_labels=columns,
    )
    axis.set(title="Mean population distributions across runs", ylabel="Mean value")
    _save(figure, stability, "population_distributions")

    variability = []
    for column in columns:
        values = per_run[(column, "mean")]
        standard_deviation = per_run[(column, "std")]
        variability.append(
            {
                "Metric": column,
                "Mean": values.mean(),
                "Standard deviation": standard_deviation.mean(),
                "Coefficient of variation": standard_deviation.mean() / values.mean()
                if values.mean() else np.nan,
                "Minimum": values.min(),
                "Maximum": values.max(),
            }
        )
    variability_data = pd.DataFrame(variability)
    variability_data.to_csv(stability / "population_variability.csv", index=False)
    figure, axis = plt.subplots()
    axis.bar(variability_data["Metric"], variability_data["Coefficient of variation"])
    axis.set(title="Population variability", ylabel="Coefficient of variation")
    _save(figure, stability, "population_variability")

    extinction = pd.DataFrame(
        {
            column: extinction_summary(data, column)["extinct"]
            for column in _metric_columns(data, ["Sheep", "Wolves"])
        }
    )
    if not extinction.empty:
        frequencies = extinction.mean() * 100
        figure, axis = plt.subplots()
        axis.bar(frequencies.index, frequencies.values, color=[SPECIES_COLORS[x] for x in frequencies.index])
        axis.set(title="Extinction frequency", ylabel="Runs extinct (%)", ylim=(0, 100))
        _save(figure, stability, "extinction_frequency")

        figure, axis = plt.subplots()
        for column in extinction.columns:
            times = extinction_summary(data, column)
            axis.hist(times.loc[times["extinct"], "extinction_time"], alpha=0.6, label=column)
        axis.set(title="Observed extinction times", xlabel="Timestep", ylabel="Runs")
        axis.legend()
        _save(figure, stability, "extinction_times")

    persistence = pd.concat(
        [population_persistence(data, column).assign(Metric=column) for column in _metric_columns(data, ["Sheep", "Wolves"])],
        ignore_index=True,
    )
    if not persistence.empty:
        persistence.to_csv(stability / "population_persistence.csv", index=False)


def _plot_movement(data: pd.DataFrame, figures: Path) -> None:
    movement = figures / "movement"
    speed_columns = [column for column in data.columns if " speed " in column]
    for species in ("Sheep", "Wolves"):
        columns = _metric_columns(data, [f"{species} speed {speed}" for speed in (1, 2, 3)])
        if not columns:
            continue
        figure, axis = plt.subplots()
        for column in columns:
            axis.plot(data.groupby("Step")[column].mean(), label=column)
        axis.set(title=f"{species} speed counts over time", xlabel="Timestep", ylabel="Animals")
        axis.legend()
        _save(figure, movement, f"{species.lower()}_speed_distribution")


def _plot_existing_metrics(data: pd.DataFrame, figures: Path) -> None:
    """Preserve the original energy and speed-count time-series plots."""
    plot_groups = {
        "energy": (
            ["Wolves total energy", "Sheep total energy", "Grass energy"],
            ["#D55E00", "#0072B2", "#009E73"],
            "Total energy",
        ),
        "average_energy": (
            ["Wolves average energy", "Sheep average energy"],
            ["#D55E00", "#0072B2"],
            "Average animal energy",
        ),
        "speed_counts": (
            [
                "Sheep speed 1", "Sheep speed 2", "Sheep speed 3",
                "Wolves speed 1", "Wolves speed 2", "Wolves speed 3",
            ],
            ["#9BD3E5", "#00A6D6", "#00008B", "#F4A3A3", "#FF0000", "#8B0000"],
            "Speed counts",
        ),
    }
    for filename, (columns, colors, title) in plot_groups.items():
        available = _metric_columns(data, columns)
        if not available:
            continue
        figure, axis = plt.subplots()
        data.groupby("Step")[available].mean().plot(
            ax=axis, color=[colors[columns.index(column)] for column in available]
        )
        axis.set(title=title, xlabel="Timestep", ylabel="Mean count or energy")
        axis.legend(loc="center left", bbox_to_anchor=(1, 0.9))
        _save(figure, figures / "legacy_metrics", filename)


def _generate_configuration_plots(data: pd.DataFrame, figures: Path) -> None:
    """Keep the existing analyses scoped to a single parameter configuration."""
    _plot_population(data, figures)
    _plot_environment(data, figures)
    _plot_stability(data, figures)
    _plot_movement(data, figures)
    _plot_existing_metrics(data, figures)


def _configuration_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    return slug or "configuration"


def _plot_configuration_comparison(data: pd.DataFrame, figures: Path) -> None:
    """Create overlaid trajectories and terminal-outcome summaries by config."""
    figures.mkdir(parents=True, exist_ok=True)
    configurations = list(data["Configuration"].drop_duplicates())
    metrics = _metric_columns(data, ["Sheep", "Wolves", "Grass"])
    colors = plt.get_cmap("tab10")
    final = (
        data.sort_values("Step")
        .groupby(["Configuration", "Run ID"], sort=False, as_index=False)
        .tail(1)
    )

    summary_rows = []
    for configuration in configurations:
        config_data = data.loc[data["Configuration"] == configuration]
        for metric in metrics:
            final_values = final.loc[
                final["Configuration"] == configuration, metric
            ]
            extinction_rate = np.nan
            if metric in ("Sheep", "Wolves"):
                extinction_rate = (
                    extinction_summary(config_data, metric)["extinct"].mean() * 100
                )
            standard_deviation = final_values.std()
            summary_rows.append(
                {
                    "Configuration": configuration,
                    "Metric": metric,
                    "Runs": final_values.count(),
                    "Final mean": final_values.mean(),
                    "Final standard deviation": standard_deviation,
                    "Final mean CI95": (
                        1.96 
                        * (0 if pd.isna(standard_deviation) else standard_deviation)
                        / np.sqrt(final_values.count())
                    ),
                    "Extinction rate (%)": extinction_rate,
                }
            )
    pd.DataFrame(summary_rows).to_csv(
        figures / "configuration_comparison_summary.csv", index=False
    )

    for metric in metrics:
        figure, axis = plt.subplots()
        for index, configuration in enumerate(configurations):
            config_data = data.loc[data["Configuration"] == configuration]
            summary = mean_confidence_interval(config_data, metric)
            color = colors(index % 10)
            axis.plot(
                summary["Step"], summary["mean"], color=color, label=configuration
            )
            axis.fill_between(
                summary["Step"],
                summary["mean"] - summary["ci95"],
                summary["mean"] + summary["ci95"],
                color=color,
                alpha=0.15,
            )
        axis.set(
            title=f"{metric} trajectories by configuration (95% CI)",
            xlabel="Timestep",
            ylabel=metric,
        )
        axis.legend()
        _save(figure, figures, f"{metric.lower()}_trajectories")

        figure, axis = plt.subplots(
            figsize=(max(7, len(configurations) * 1.5), 4)
        )
        values = [
            final.loc[final["Configuration"] == name, metric].dropna()
            for name in configurations
        ]
        axis.boxplot(values, tick_labels=configurations, showmeans=True)
        axis.tick_params(axis="x", labelrotation=25)
        axis.set(
            title=f"Final {metric} by configuration",
            xlabel="Parameter configuration",
            ylabel=f"Final {metric}",
        )
        _save(figure, figures, f"{metric.lower()}_final_comparison")


def generate_all_plots(experiment_dir: Path) -> None:
    """Generate per-configuration analyses and comparisons when available."""
    data = load_results(experiment_dir)
    figures = experiment_dir / "figures"
    if "Configuration" not in data:
        data["Configuration"] = "baseline"
    configurations = list(data["Configuration"].drop_duplicates())
    if len(configurations) == 1:
        _generate_configuration_plots(data, figures)
        return

    for index, configuration in enumerate(configurations, 1):
        slug = f"{index:02d}_{_configuration_slug(configuration)}"
        _generate_configuration_plots(
            data.loc[data["Configuration"] == configuration],
            figures / "configurations" / slug,
        )
    _plot_configuration_comparison(
        data, figures / "configuration_comparison"
    )


def _latest_experiment(output_root: Path) -> Path:
    experiments = sorted(output_root.glob("experiment_*"))
    if not experiments:
        raise FileNotFoundError(f"No experiments found under {output_root}")
    return experiments[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", nargs="?", type=Path)
    parser.add_argument(
        "--output-root", type=Path, default=Path(__file__).with_name("simulation_output")
    )
    args = parser.parse_args()
    experiment_dir = args.experiment or _latest_experiment(args.output_root)
    generate_all_plots(experiment_dir)
    print(f"Figures saved to {experiment_dir / 'figures'}")


if __name__ == "__main__":
    main()
