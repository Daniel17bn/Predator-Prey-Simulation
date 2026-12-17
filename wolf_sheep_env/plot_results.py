"""Headless statistical analysis and plotting for saved simulation results."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from analysis import (
    build_factorial_comparison_tables,
    extinction_summary,
    kaplan_meier_summary,
    mean_confidence_interval,
    wilson_confidence_interval,
    write_analysis_outputs,
)
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize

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
    data: pd.DataFrame,
    column: str,
    title: str,
    directory: Path,
    filename: str,
    distinguish_seeds: bool = False,
) -> None:
    summary = mean_confidence_interval(data, column)
    figure, axis = plt.subplots(figsize=(9, 5))
    runs = list(data.groupby("Run ID", sort=True))
    seeds = [run["Seed"].iloc[0] for _, run in runs]
    color_map = plt.get_cmap("turbo")
    normalization = Normalize(min(seeds), max(seeds)) if seeds else Normalize(0, 1)
    for _, run in runs:
        seed = run["Seed"].iloc[0]
        color = (
            color_map(normalization(seed))
            if distinguish_seeds
            else SPECIES_COLORS.get(column, "#333333")
        )
        axis.plot(run["Step"], run[column], color=color, alpha=0.35, linewidth=0.8)
    axis.plot(summary["Step"], summary["mean"], color=SPECIES_COLORS.get(column, "#333333"), label=f"Mean {column}")
    axis.fill_between(
        summary["Step"], summary["mean"] - summary["ci95"],
        summary["mean"] + summary["ci95"], color=SPECIES_COLORS.get(column, "#333333"),
        alpha=0.2, label="95% CI",
    )
    axis.set(title=title, xlabel="Timestep", ylabel=column)
    axis.legend()
    if distinguish_seeds and seeds:
        colorbar = figure.colorbar(
            ScalarMappable(norm=normalization, cmap=color_map),
            ax=axis,
            pad=0.02,
        )
        colorbar.set_label("Random seed")
    _save(figure, directory, filename)


def _plot_population(
    data: pd.DataFrame, figures: Path, tables: dict[str, pd.DataFrame]
) -> None:
    population = figures / "population"
    for column in _metric_columns(data, ["Sheep", "Wolves", "Grass"]):
        _individual_and_mean_plot(
            data, column, f"{column} trajectories", population,
            f"{column.lower()}_individual_and_mean_trajectories",
            distinguish_seeds=column in ("Sheep", "Wolves"),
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

    for column in _metric_columns(data, ["Sheep", "Wolves"]):
        _plot_conditional_population(tables["time_series_summary"], column, population)

    _plot_long_term_trends(tables["long_term_trends"], population)
    _plot_population_ratio(tables["time_series_summary"], population)
    _plot_birth_death_rates(tables["time_series_summary"], population)


def _plot_conditional_population(
    summary: pd.DataFrame, column: str, directory: Path
) -> None:
    figure, axis = plt.subplots(figsize=(9, 5))
    color = SPECIES_COLORS[column]
    axis.plot(
        summary["Step"],
        summary[f"Conditional mean {column}"],
        color=color,
        label=f"Mean {column} among surviving runs",
    )
    deviation = summary[f"Conditional standard deviation {column}"].fillna(0)
    axis.fill_between(
        summary["Step"],
        np.maximum(0, summary[f"Conditional mean {column}"] - deviation),
        summary[f"Conditional mean {column}"] + deviation,
        color=color,
        alpha=0.2,
        label="Mean ± 1 SD across surviving runs",
    )
    risk_axis = axis.twinx()
    risk_axis.plot(
        summary["Step"],
        summary[f"Surviving {column} runs"],
        color="#555555",
        linestyle="--",
        linewidth=1,
        label="Surviving runs",
    )
    axis.set(
        title=f"{column} population conditional on survival",
        xlabel="Timestep",
        ylabel=f"{column} population",
    )
    risk_axis.set_ylabel("Surviving runs (of all runs)")
    handles, labels = axis.get_legend_handles_labels()
    risk_handles, risk_labels = risk_axis.get_legend_handles_labels()
    axis.legend(handles + risk_handles, labels + risk_labels, loc="best")
    _save(figure, directory, f"{column.lower()}_conditional_population")


def _plot_long_term_trends(
    trends: pd.DataFrame, directory: Path
) -> None:
    if trends.empty:
        return
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for axis, species in zip(axes, ("Sheep", "Wolves")):
        selected = trends.loc[trends["Species"] == species]
        axis.errorbar(
            selected["Period"],
            selected["Mean population"],
            yerr=[
                selected["Mean population"] - selected["95% CI lower"],
                selected["95% CI upper"] - selected["Mean population"],
            ],
            marker="o",
            capsize=3,
            color=SPECIES_COLORS[species],
        )
        axis.set(title=species, xlabel="Timestep period", ylabel="Mean population")
        axis.tick_params(axis="x", rotation=25)
    figure.suptitle("Long-term mean population by period (95% CI across runs)")
    _save(figure, directory, "long_term_population_trends")


def _plot_population_ratio(
    summary: pd.DataFrame, directory: Path
) -> None:
    ratio = summary["Mean sheep-to-wolf ratio"]
    count = summary["Runs with defined sheep-to-wolf ratio"]
    figure, axis = plt.subplots(figsize=(9, 5))
    axis.plot(
        summary["Step"],
        ratio,
        color="#6A3D9A",
        label="Mean ratio among runs with wolves",
    )
    axis.fill_between(
        summary["Step"],
        summary["95% CI lower sheep-to-wolf ratio"],
        summary["95% CI upper sheep-to-wolf ratio"],
        color="#6A3D9A",
        alpha=0.2,
        label="95% CI across defined run-level ratios",
    )
    axis.fill_between(
        summary["Step"],
        0,
        1,
        where=count.eq(0),
        transform=axis.get_xaxis_transform(),
        color="#777777",
        alpha=0.2,
        hatch="///",
        label="Undefined: no runs have wolves",
    )
    count_axis = axis.twinx()
    count_axis.plot(
        summary["Step"],
        count,
        color="#555555",
        linestyle=":",
        label="Runs with defined ratio",
    )
    axis.set(
        title="Sheep-to-wolf population ratio",
        xlabel="Timestep",
        ylabel="Sheep per wolf",
    )
    count_axis.set_ylabel("Runs with wolves")
    handles, labels = axis.get_legend_handles_labels()
    count_handles, count_labels = count_axis.get_legend_handles_labels()
    axis.legend(handles + count_handles, labels + count_labels, loc="best")
    _save(figure, directory, "sheep_to_wolf_population_ratio")


def _plot_birth_death_rates(
    summary: pd.DataFrame, directory: Path
) -> None:
    required = [
        f"Mean {species} {event} per timestep"
        for species in ("Sheep", "Wolves")
        for event in ("births", "deaths")
    ]
    if not all(column in summary for column in required):
        return

    figure, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for axis, species in zip(axes, ("Sheep", "Wolves")):
        for event, color, linestyle in (
            ("births", "#009E73", "-"),
            ("deaths", "#D55E00", "--"),
        ):
            label = f"{species} {event}"
            mean_col = f"Mean {label} per timestep"
            lower_col = f"95% CI lower {label}"
            upper_col = f"95% CI upper {label}"
            axis.plot(
                summary["Step"],
                summary[mean_col],
                color=color,
                linestyle=linestyle,
                label=event.capitalize(),
            )
            axis.fill_between(
                summary["Step"],
                summary[lower_col],
                summary[upper_col],
                color=color,
                alpha=0.15,
            )
        axis.set(title=species, xlabel="Timestep", ylabel="Events per run per timestep")
        axis.legend()
    figure.suptitle("Births and deaths (mean and 95% CI across runs)")
    _save(figure, directory, "births_and_deaths")


def _plot_environment(data: pd.DataFrame, figures: Path) -> None:
    environment = figures / "environment"
    grass_enabled = "param_grass" not in data or data["param_grass"].astype(bool).any()
    if "Grass" in data and grass_enabled:
        _individual_and_mean_plot(data, "Grass", "Grass availability", environment, "grass_availability")
    for population in _metric_columns(data, ["Sheep", "Wolves"]):
        if "Grass" not in data or not grass_enabled:
            continue
        figure, axis = plt.subplots()
        for _, run in data.groupby("Run ID"):
            axis.scatter(run["Grass"], run[population], s=3, alpha=0.15)
        axis.set(title=f"{population} versus grass availability", xlabel="Grass", ylabel=population)
        _save(figure, environment, f"{population.lower()}_vs_grass")


def _plot_stability(
    data: pd.DataFrame, figures: Path, tables: dict[str, pd.DataFrame]
) -> None:
    stability = figures / "stability"
    columns = _metric_columns(data, ["Sheep", "Wolves", "Grass"])
    if not columns:
        return
    per_run = data.groupby("Run ID")[columns].mean()
    figure, axis = plt.subplots()
    axis.boxplot(
        [per_run[column].dropna() for column in columns],
        tick_labels=columns,
    )
    axis.set(
        title="Per-run mean population distributions",
        ylabel="Mean population over simulation",
    )
    _save(figure, stability, "population_distributions")

    time_series = tables["time_series_summary"]
    variability_rows = []
    for column in columns:
        values = data.groupby("Run ID")[column]
        run_means = values.mean()
        run_stds = values.std(ddof=0)
        variability_rows.append(
            {
                "Metric": column,
                "Mean": run_means.mean(),
                "Standard deviation": run_stds.mean(),
                "Coefficient of variation": (
                    (run_stds / run_means.where(run_means > 0)).mean()
                ),
                "Minimum": run_means.min(),
                "Maximum": run_means.max(),
            }
        )
    pd.DataFrame(variability_rows).to_csv(
        stability / "population_variability.csv", index=False
    )
    figure, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    for species in ("Sheep", "Wolves"):
        axes[0].plot(
            time_series["Step"],
            time_series[f"Standard deviation {species}"],
            color=SPECIES_COLORS[species],
            label=species,
        )
        mean = time_series[f"Mean {species}"]
        cv = time_series[f"Standard deviation {species}"].div(mean.where(mean > 0))
        axes[1].plot(
            time_series["Step"],
            cv,
            color=SPECIES_COLORS[species],
            label=species,
        )
    axes[0].set_ylabel("Standard deviation across runs")
    axes[0].set_title("Population standard deviation over time")
    axes[1].set(
        title="Coefficient of variation over time",
        xlabel="Timestep",
        ylabel="Standard deviation / mean",
    )
    axes[0].legend()
    axes[1].legend()
    _save(figure, stability, "population_variability")

    per_run_summary = tables["per_run_summary"]
    flags = {
        "Sheep extinct": ~per_run_summary["Sheep survives to final timestep"],
        "Wolves extinct": ~per_run_summary["Wolves survives to final timestep"],
        "Both extinct": (
            ~per_run_summary["Sheep survives to final timestep"]
            & ~per_run_summary["Wolves survives to final timestep"]
        ),
        "Both survive": per_run_summary["Both species survive to final timestep"],
    }
    counts = [int(flag.sum()) for flag in flags.values()]
    percentages = [count / len(per_run_summary) * 100 for count in counts]
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    labels = list(flags)
    axes[0].bar(labels, counts, color=["#0072B2", "#D55E00", "#7A5195", "#009E73"])
    axes[0].set(title="Run counts", ylabel="Runs (unit of analysis)")
    axes[1].bar(
        labels,
        percentages,
        color=["#0072B2", "#D55E00", "#7A5195", "#009E73"],
    )
    axes[1].set(title="Run percentages", ylabel="Runs (%)", ylim=(0, 100))
    for axis in axes:
        axis.tick_params(axis="x", labelrotation=25)
    figure.suptitle("Extinction and coexistence outcomes")
    _save(figure, stability, "extinction_frequency")

    for column in ("Sheep", "Wolves"):
        observations = extinction_summary(data, column)
        extinct_times = observations.loc[
            observations["extinct"], "extinction_time"
        ].astype(int)
        never_extinct = int((~observations["extinct"]).sum())
        final_step = int(observations["last_step"].max())
        early_cutoff = final_step * 0.2
        early = extinct_times[extinct_times < early_cutoff]
        late = extinct_times[extinct_times >= early_cutoff]
        figure, axis = plt.subplots(figsize=(8, 4.5))
        axis.axvspan(0, early_cutoff, color="#56B4E9", alpha=0.12, label="Early")
        axis.axvspan(
            early_cutoff,
            final_step,
            color="#E69F00",
            alpha=0.1,
            label="Late",
        )
        bins = np.linspace(0, final_step, 21)
        axis.hist(early, bins=bins, color="#0072B2", alpha=0.8, label="Early extinctions")
        axis.hist(late, bins=bins, color="#D55E00", alpha=0.8, label="Late extinctions")
        axis.set(
            title=(
                f"{column} extinction times "
                f"({never_extinct}/{len(observations)} runs not extinct)"
            ),
            xlabel="Extinction timestep",
            ylabel="Runs",
        )
        axis.legend()
        _save(figure, stability, f"{column.lower()}_extinction_times")

    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    for axis, column in zip(axes, ("Sheep", "Wolves")):
        observations = extinction_summary(data, column)
        extinct_times = observations.loc[
            observations["extinct"], "extinction_time"
        ].astype(int)
        early_cutoff = int(observations["last_step"].max() * 0.2)
        axis.axvspan(0, early_cutoff, color="#56B4E9", alpha=0.12)
        axis.axvspan(early_cutoff, int(data["Step"].max()), color="#E69F00", alpha=0.1)
        axis.hist(
            extinct_times,
            bins=np.linspace(0, int(data["Step"].max()), 21),
            color=SPECIES_COLORS[column],
            alpha=0.8,
        )
        axis.set(
            title=f"{column} (not extinct: {(~observations['extinct']).sum()})",
            xlabel="Extinction timestep",
            ylabel="Runs",
        )
    figure.suptitle("Extinction time distributions by species")
    _save(figure, stability, "extinction_times")

    figure, axis = plt.subplots(figsize=(9, 5))
    survival_tables = tables["survival_curves"]
    for label, color in (
        ("Sheep", "#0072B2"),
        ("Wolves", "#D55E00"),
        ("Both species", "#009E73"),
    ):
        survival = survival_tables.loc[survival_tables["Species"] == label]
        axis.step(
            survival["Step"],
            survival["Survival percentage"],
            where="post",
            color=color,
            label=label,
        )
        axis.fill_between(
            survival["Step"],
            survival["95% CI lower"] * 100,
            survival["95% CI upper"] * 100,
            step="post",
            color=color,
            alpha=0.15,
        )
    axis.set(
        title="Species persistence (Kaplan-Meier with 95% Greenwood CIs)",
        xlabel="Timestep",
        ylabel="Runs still alive (%)",
        ylim=(0, 103),
    )
    axis.legend()
    _save(figure, stability, "species_survival_curves")

    persistence = pd.concat(
        [population_persistence(data, column).assign(Metric=column) for column in _metric_columns(data, ["Sheep", "Wolves"])],
        ignore_index=True,
    )
    if not persistence.empty:
        persistence.to_csv(stability / "population_persistence.csv", index=False)


def _plot_movement(data: pd.DataFrame, figures: Path) -> None:
    movement = figures / "movement"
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


def _generate_configuration_plots(
    data: pd.DataFrame, figures: Path, analysis_dir: Path
) -> dict[str, pd.DataFrame]:
    """Keep the existing analyses scoped to a single parameter configuration."""
    tables = write_analysis_outputs(data, analysis_dir)
    _plot_population(data, figures, tables)
    _plot_environment(data, figures)
    _plot_stability(data, figures, tables)
    _plot_movement(data, figures)
    _plot_existing_metrics(data, figures)
    return tables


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
        run_finals = final.loc[final["Configuration"] == configuration]
        surviving_both = (
            (run_finals["Sheep"] > 0) & (run_finals["Wolves"] > 0)
        )
        both_successes = int(surviving_both.sum())
        both_lower, both_upper = wilson_confidence_interval(
            both_successes, len(run_finals)
        )
        for metric in metrics:
            final_values = final.loc[
                final["Configuration"] == configuration, metric
            ]
            interval_data = pd.DataFrame(
                {"Step": 0, metric: final_values.to_numpy()}
            )
            interval = mean_confidence_interval(interval_data, metric).iloc[0]
            extinction_rate = np.nan
            extinction_lower = np.nan
            extinction_upper = np.nan
            if metric in ("Sheep", "Wolves"):
                extinct_count = int(
                    extinction_summary(config_data, metric)["extinct"].sum()
                )
                extinction_rate = extinct_count / len(final_values) * 100
                extinction_lower, extinction_upper = (
                    value * 100
                    for value in wilson_confidence_interval(
                        extinct_count, len(final_values)
                    )
                )
            summary_rows.append(
                {
                    "Configuration": configuration,
                    "Metric": metric,
                    "Runs": final_values.count(),
                    "Final timestep": int(config_data["Step"].max()),
                    "Final mean": final_values.mean(),
                    "Final standard deviation": final_values.std(),
                    "Final mean 95% CI lower": interval["ci95_lower"],
                    "Final mean 95% CI upper": interval["ci95_upper"],
                    "Extinction rate (%)": extinction_rate,
                    "Extinction rate 95% CI lower (%)": extinction_lower,
                    "Extinction rate 95% CI upper (%)": extinction_upper,
                    "Both species survival (%)": (
                        both_successes / len(run_finals) * 100
                        if len(run_finals)
                        else np.nan
                    ),
                    "Both species survival 95% CI lower (%)": both_lower * 100,
                    "Both species survival 95% CI upper (%)": both_upper * 100,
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
            title=f"{metric} trajectories by configuration (95% CI across runs)",
            xlabel="Timestep (configurations may have different endpoints)",
            ylabel=metric,
        )
        axis.legend()
        _save(figure, figures, f"{metric.lower()}_trajectories")

        figure, axis = plt.subplots(
            figsize=(max(9, len(configurations) * 2.2), 5)
        )
        values = [
            final.loc[final["Configuration"] == name, metric].dropna()
            for name in configurations
        ]
        horizons = [
            int(data.loc[data["Configuration"] == name, "Step"].max())
            for name in configurations
        ]
        labels = [
            f"{name.replace('_', ' ')}\n(t={horizon})"
            for name, horizon in zip(configurations, horizons)
        ]
        axis.boxplot(values, tick_labels=labels, showmeans=True)
        axis.tick_params(axis="x", labelrotation=20, labelsize=8)
        axis.set(
            title=f"Final {metric} at each configuration's endpoint",
            xlabel="Configuration (final timestep)",
            ylabel=f"Final {metric}",
        )
        _save(figure, figures, f"{metric.lower()}_final_comparison")


def _plot_factorial_comparisons(
    data: pd.DataFrame, figures: Path, tables: dict[str, pd.DataFrame]
) -> None:
    """Plot cell-level coexistence and paired survival curves for two factors."""
    if not tables or tables["factorial_cell_summary"].empty:
        return

    cells = tables["factorial_cell_summary"]
    factor_columns = [
        column
        for column in cells.columns
        if column.startswith("param_")
    ]
    if len(factor_columns) != 2:
        return
    factor_a, factor_b = factor_columns
    directory = figures / "factorial_comparison"
    comparison_horizon = int(cells["Comparison horizon"].iloc[0])

    for x_factor, line_factor in ((factor_b, factor_a), (factor_a, factor_b)):
        figure, axis = plt.subplots(figsize=(8, 5))
        for line_index, line_level in enumerate(sorted(cells[line_factor].unique())):
            selected = cells.loc[cells[line_factor] == line_level].sort_values(
                x_factor
            )
            means = selected["Both species survive (%)"]
            lower = selected["95% CI lower Both species survive (%)"]
            upper = selected["95% CI upper Both species survive (%)"]
            axis.errorbar(
                selected[x_factor],
                means,
                yerr=[means - lower, upper - means],
                marker="o",
                capsize=3,
                label=f"{line_factor.removeprefix('param_')}={line_level:g}",
                color=plt.get_cmap("tab10")(line_index),
            )
        axis.set(
            title=f"Both-species survival at common horizon (step {comparison_horizon})",
            xlabel=x_factor.removeprefix("param_").replace("_", " "),
            ylabel="Runs with both species alive (%)",
            ylim=(0, 105),
        )
        axis.legend(title=line_factor.removeprefix("param_").replace("_", " "))
        _save(
            figure,
            directory,
            f"coexistence_by_{x_factor.removeprefix('param_')}",
        )

    grass_factor = (
        "param_initial_grass_patches"
        if "param_initial_grass_patches" in data
        else factor_a
    )
    regrowth_factor = factor_b if grass_factor == factor_a else factor_a
    grass_levels = sorted(data[grass_factor].dropna().unique())
    regrowth_levels = sorted(data[regrowth_factor].dropna().unique())
    figure, axes = plt.subplots(
        1,
        len(grass_levels),
        figsize=(5 * len(grass_levels), 4.5),
        sharey=True,
        squeeze=False,
    )
    axes = axes[0]
    for axis, grass_level in zip(axes, grass_levels):
        selected_data = data.loc[data[grass_factor] == grass_level]
        for line_index, regrowth_level in enumerate(regrowth_levels):
            configuration = selected_data.loc[
                selected_data[regrowth_factor] == regrowth_level,
                "Configuration",
            ].drop_duplicates()
            if len(configuration) != 1:
                continue
            config_data = selected_data.loc[
                selected_data["Configuration"] == configuration.iloc[0]
            ]
            both = config_data[["Run ID", "Seed", "Step", "Sheep", "Wolves"]].copy()
            both["Both species"] = (
                (both["Sheep"] > 0) & (both["Wolves"] > 0)
            ).astype(int)
            survival = kaplan_meier_summary(both, "Both species")
            axis.step(
                survival["Step"],
                survival["Survival percentage"],
                where="post",
                label=f"{regrowth_factor.removeprefix('param_')}={regrowth_level:g}",
                color=plt.get_cmap("tab10")(line_index),
            )
            axis.fill_between(
                survival["Step"],
                survival["95% CI lower"] * 100,
                survival["95% CI upper"] * 100,
                step="post",
                color=plt.get_cmap("tab10")(line_index),
                alpha=0.12,
            )
        axis.set(
            title=f"{grass_factor.removeprefix('param_')}={grass_level:g}",
            xlabel="Timestep",
            ylim=(0, 103),
        )
    axes[0].set_ylabel("Runs with both species alive (%)")
    axes[-1].legend(title=regrowth_factor.removeprefix("param_").replace("_", " "))
    figure.suptitle("Coexistence persistence by regeneration and initial grass")
    _save(figure, directory, "coexistence_survival_by_regrowth")


def generate_all_plots(experiment_dir: Path) -> None:
    """Generate per-configuration analyses and comparisons when available."""
    data = load_results(experiment_dir)
    figures = experiment_dir / "figures"
    if "Configuration" not in data:
        data["Configuration"] = "baseline"
    configurations = list(data["Configuration"].drop_duplicates())
    if len(configurations) == 1:
        _generate_configuration_plots(data, figures, experiment_dir / "analysis")
        return

    survival_tables = []
    for index, configuration in enumerate(configurations, 1):
        slug = f"{index:02d}_{_configuration_slug(configuration)}"
        tables = _generate_configuration_plots(
            data.loc[data["Configuration"] == configuration],
            figures / "configurations" / slug,
            experiment_dir / "analysis" / "configurations" / slug,
        )
        survival_tables.append(tables["survival_curves"])
    analysis_dir = experiment_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    pd.concat(survival_tables, ignore_index=True).to_csv(
        analysis_dir / "survival_curves.csv", index=False
    )
    factorial_tables = build_factorial_comparison_tables(data)
    for name, table in factorial_tables.items():
        table.to_csv(analysis_dir / f"{name}.csv", index=False)
    _plot_configuration_comparison(
        data, figures / "configuration_comparison"
    )
    _plot_factorial_comparisons(data, figures, factorial_tables)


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
