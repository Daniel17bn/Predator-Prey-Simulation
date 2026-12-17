"""Reusable statistical summaries for saved wolf-sheep experiments."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

POPULATIONS = ("Sheep", "Wolves")
LONG_TERM_WINDOW = 1000
SURVIVAL_METRICS = ("Sheep", "Wolves", "Both species")


def mean_confidence_interval(data: pd.DataFrame, column: str) -> pd.DataFrame:
    """Summarize a timestep metric with a two-sided 95% Student-t CI."""
    if column not in data:
        raise ValueError(f"Metric column not found: {column}")

    summary = (
        data.groupby("Step")[column]
        .agg(["mean", "std", "count", "min", "max"])
        .reset_index()
    )
    summary["ci95"] = np.nan
    valid = summary["count"] > 1
    critical = t.ppf(0.975, summary.loc[valid, "count"] - 1)
    summary.loc[valid, "ci95"] = (
        critical
        * summary.loc[valid, "std"]
        / np.sqrt(summary.loc[valid, "count"])
    )
    summary["ci95_lower"] = summary["mean"] - summary["ci95"]
    summary["ci95_upper"] = summary["mean"] + summary["ci95"]
    return summary


def extinction_summary(data: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return each run's first extinction time and right-censoring endpoint."""
    if column not in data:
        raise ValueError(f"Metric column not found: {column}")

    rows = []
    for run_id, run in data.groupby("Run ID", sort=True):
        run = run.sort_values("Step")
        zeroes = run.loc[run[column] <= 0, "Step"]
        rows.append(
            {
                "Run ID": run_id,
                "Seed": run["Seed"].iloc[0] if "Seed" in run else np.nan,
                "extinct": not zeroes.empty,
                "extinction_time": zeroes.iloc[0] if not zeroes.empty else np.nan,
                "last_step": run["Step"].max(),
            }
        )
    return pd.DataFrame(rows)


def _validate_complete_runs(data: pd.DataFrame) -> None:
    """Reject missing/repeated timesteps and non-absorbing extinction records."""
    for run_id, run in data.groupby("Run ID", sort=True):
        steps = run["Step"].to_numpy()
        if len(steps) == 0 or steps[0] != 0 or not np.array_equal(
            steps, np.arange(steps[-1] + 1)
        ):
            raise ValueError(f"Run {run_id} must have one row for every step from 0")

        for column in POPULATIONS:
            if column not in run:
                continue
            zeroes = np.flatnonzero(run[column].to_numpy() <= 0)
            if zeroes.size and np.any(run[column].to_numpy()[zeroes[0] :] != 0):
                raise ValueError(
                    f"Run {run_id} has non-zero {column} after extinction"
                )

    durations = data.groupby("Run ID")["Step"].max().unique()
    if len(durations) != 1:
        raise ValueError("All runs in a configuration must have the same duration")


def _ci_for_values(values: Iterable[float]) -> tuple[float, float, float, int]:
    sample = pd.Series(values, dtype="float64").dropna()
    count = len(sample)
    mean = sample.mean() if count else np.nan
    if count > 1:
        margin = t.ppf(0.975, count - 1) * sample.std(ddof=1) / np.sqrt(count)
        return mean, mean - margin, mean + margin, count
    if count == 1:
        return mean, np.nan, np.nan, count
    return np.nan, np.nan, np.nan, 0


def _wilson_interval(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return np.nan, np.nan
    z = 1.959963984540054
    proportion = successes / total
    denominator = 1 + z**2 / total
    center = (proportion + z**2 / (2 * total)) / denominator
    margin = (
        z
        * np.sqrt(
            proportion * (1 - proportion) / total
            + z**2 / (4 * total**2)
        )
        / denominator
    )
    return center - margin, center + margin


def wilson_confidence_interval(successes: int, total: int) -> tuple[float, float]:
    """Return a two-sided 95% Wilson interval for a binomial proportion."""
    return _wilson_interval(successes, total)


def build_factorial_comparison_tables(
    data: pd.DataFrame, bootstrap_samples: int = 4000
) -> dict[str, pd.DataFrame]:
    """Summarize paired simple effects for a two-factor numeric design."""
    if bootstrap_samples <= 0:
        raise ValueError("bootstrap_samples must be positive")
    factors = [
        column
        for column in data.columns
        if column.startswith("param_")
        and pd.api.types.is_numeric_dtype(data[column])
        and not pd.api.types.is_bool_dtype(data[column])
        and data[column].nunique(dropna=True) > 1
        and data.groupby("Configuration")[column].nunique(dropna=True).le(1).all()
    ]
    if len(factors) != 2 or "Configuration" not in data:
        return {}

    factor_a, factor_b = factors
    comparison_horizon = int(data.groupby("Configuration")["Step"].max().min())
    outcomes: dict[tuple[float, float], dict[int, dict[str, float]]] = {}
    for configuration, group in data.groupby("Configuration", sort=False):
        if group[[factor_a, factor_b]].drop_duplicates().shape[0] != 1:
            raise ValueError(
                f"Configuration {configuration!r} has multiple factorial settings"
            )
        settings = group.iloc[0]
        level_a, level_b = settings[factor_a], settings[factor_b]
        cell = outcomes.setdefault((level_a, level_b), {})
        for seed, run in group.groupby("Seed", sort=True):
            if run["Run ID"].nunique() != 1 or seed in cell:
                raise ValueError(
                    f"Configuration {configuration!r} must have one run per seed"
                )
            run = run.loc[run["Step"] <= comparison_horizon].sort_values("Step")
            if run.empty or run["Step"].max() < comparison_horizon:
                raise ValueError(
                    f"Run for configuration {configuration!r}, seed {seed} "
                    f"does not reach common horizon {comparison_horizon}"
                )
            sheep_extinction = run.loc[run["Sheep"] <= 0, "Step"]
            wolf_extinction = run.loc[run["Wolves"] <= 0, "Step"]
            extinction_times = [
                values.iloc[0]
                for values in (sheep_extinction, wolf_extinction)
                if not values.empty
            ]
            duration = (
                min(extinction_times) if extinction_times else comparison_horizon
            )
            final = run.iloc[-1]
            cell[int(seed)] = {
                "Both species survive (%)": float(
                    final["Sheep"] > 0 and final["Wolves"] > 0
                )
                * 100,
                "Coexistence duration (steps; capped at horizon)": float(duration),
            }

    cell_rows = []
    for (level_a, level_b), seeds in outcomes.items():
        if not seeds:
            continue
        row = {
            factor_a: level_a,
            factor_b: level_b,
            "Comparison horizon": comparison_horizon,
            "Runs": len(seeds),
        }
        for metric in (
            "Both species survive (%)",
            "Coexistence duration (steps; capped at horizon)",
        ):
            values = np.array([run[metric] for run in seeds.values()], dtype=float)
            if metric == "Both species survive (%)":
                successes = int(np.count_nonzero(values))
                lower, upper = wilson_confidence_interval(successes, len(values))
                row[metric] = values.mean()
                row["95% CI lower " + metric] = lower * 100
                row["95% CI upper " + metric] = upper * 100
            else:
                mean, lower, upper, _ = _ci_for_values(values)
                row["Mean " + metric] = mean
                row["Median " + metric] = float(np.median(values))
                row["95% CI lower " + metric] = lower
                row["95% CI upper " + metric] = upper
        cell_rows.append(row)

    effect_rows = []
    rng = np.random.default_rng(45)
    levels = {
        factor_a: sorted({cell[0] for cell in outcomes}),
        factor_b: sorted({cell[1] for cell in outcomes}),
    }
    for factor, other_factor in ((factor_a, factor_b), (factor_b, factor_a)):
        factor_index = 0 if factor == factor_a else 1
        for other_level in levels[other_factor]:
            for index, level_a in enumerate(levels[factor]):
                for level_b in levels[factor][index + 1 :]:
                    cell_a = (
                        (level_a, other_level)
                        if factor_index == 0
                        else (other_level, level_a)
                    )
                    cell_b = (
                        (level_b, other_level)
                        if factor_index == 0
                        else (other_level, level_b)
                    )
                    if cell_a not in outcomes or cell_b not in outcomes:
                        continue
                    shared_seeds = sorted(
                        set(outcomes[cell_a]) & set(outcomes[cell_b])
                    )
                    if not shared_seeds:
                        continue
                    for metric in (
                        "Both species survive (%)",
                        "Coexistence duration (steps; capped at horizon)",
                    ):
                        differences = np.array(
                            [
                                outcomes[cell_b][seed][metric]
                                - outcomes[cell_a][seed][metric]
                                for seed in shared_seeds
                            ],
                            dtype=float,
                        )
                        estimate = float(differences.mean())
                        samples = rng.choice(
                            differences,
                            size=(bootstrap_samples, len(differences)),
                            replace=True,
                        ).mean(axis=1)
                        lower, upper = np.quantile(samples, [0.025, 0.975])
                        effect_rows.append(
                            {
                                "Factor": factor.removeprefix("param_"),
                                "Other factor": other_factor.removeprefix("param_"),
                                "Other factor level": other_level,
                                "Level A": level_a,
                                "Level B": level_b,
                                "Comparison horizon": comparison_horizon,
                                "Metric": metric,
                                "Difference (B minus A)": estimate,
                                "Paired runs": len(shared_seeds),
                                "95% bootstrap CI lower": lower,
                                "95% bootstrap CI upper": upper,
                            }
                        )

    return {
        "factorial_cell_summary": pd.DataFrame(cell_rows),
        "factorial_effects": pd.DataFrame(effect_rows),
    }


def _long_term_summary(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    last_step = int(data["Step"].max())
    for start in range(0, last_step + 1, LONG_TERM_WINDOW):
        end_exclusive = min(start + LONG_TERM_WINDOW, last_step + 1)
        end = end_exclusive - 1
        selected = data.loc[
            (data["Step"] >= start)
            & (data["Step"] < end_exclusive)
        ]
        if selected.empty:
            continue
        by_run = selected.groupby("Run ID")
        for column in POPULATIONS:
            if column not in selected:
                continue
            run_means = by_run[column].mean()
            mean, lower, upper, count = _ci_for_values(run_means)
            rows.append(
                {
                    "Period": f"{start}-{end}",
                    "Start timestep": start,
                    "End timestep": end,
                    "Species": column,
                    "Runs": count,
                    "Mean population": mean,
                    "Median population": run_means.median(),
                    "Standard deviation across runs": run_means.std(ddof=1),
                    "95% CI lower": lower,
                    "95% CI upper": upper,
                }
            )
    return pd.DataFrame(rows)


def build_analysis_tables(
    data: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Create reproducible per-run, aggregate, long-term, and time-series tables."""
    required = {"Run ID", "Seed", "Step", *POPULATIONS}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Simulation results are missing columns: {sorted(missing)}")

    data = data.sort_values(["Run ID", "Step"]).reset_index(drop=True)
    _validate_complete_runs(data)
    last_step = int(data["Step"].max())

    per_run_rows = []
    for run_id, run in data.groupby("Run ID", sort=True):
        row: dict[str, object] = {
            "Run ID": run_id,
            "Seed": run["Seed"].iloc[0],
        }
        if "Run duration seconds" in run:
            row["Run duration seconds"] = run["Run duration seconds"].iloc[0]
        extinctions = {}
        extinction_times = {}
        for column in POPULATIONS:
            values = run[column]
            extinct = values <= 0
            extinction_time = (
                run.loc[extinct, "Step"].iloc[0] if extinct.any() else np.nan
            )
            extinctions[column] = bool(extinct.any())
            extinction_times[column] = extinction_time
            row.update(
                {
                    f"Final {column}": values.iloc[-1],
                    f"Mean {column} population": values.mean(),
                    f"Maximum {column} population": values.max(),
                    f"{column} extinction timestep": extinction_time,
                    f"{column} survives to final timestep": not extinct.any(),
                    f"{column} population standard deviation over time": values.std(
                        ddof=0
                    ),
                }
            )
        coexistence_ended = [
            timestep
            for timestep in extinction_times.values()
            if not pd.isna(timestep)
        ]
        coexistence_end = min(coexistence_ended) if coexistence_ended else np.nan
        row["Coexistence ended timestep"] = coexistence_end
        row["Coexistence duration (steps; capped at horizon)"] = (
            coexistence_end if not pd.isna(coexistence_end) else run["Step"].max()
        )
        row["Both species survive to final timestep"] = not any(
            extinctions.values()
        )
        per_run_rows.append(row)
    per_run = pd.DataFrame(per_run_rows)

    time_series_rows = []
    for column in POPULATIONS:
        summary = mean_confidence_interval(data, column).rename(
            columns={
                "mean": f"Mean {column}",
                "std": f"Standard deviation {column}",
                "count": f"Observations {column}",
                "ci95_lower": f"95% CI lower {column}",
                "ci95_upper": f"95% CI upper {column}",
            }
        )
        summary[f"Surviving {column} runs"] = (
            data.assign(_alive=data[column] > 0)
            .groupby("Step")["_alive"]
            .sum()
            .to_numpy()
        )
        keep = [
            "Step",
            f"Mean {column}",
            f"Standard deviation {column}",
            f"Observations {column}",
            f"95% CI lower {column}",
            f"95% CI upper {column}",
            f"Surviving {column} runs",
        ]
        time_series_rows.append(summary[keep].set_index("Step"))
    time_series = pd.concat(time_series_rows, axis=1).reset_index()
    for column in POPULATIONS:
        conditional = mean_confidence_interval(
            data.loc[data[column] > 0], column
        ).set_index("Step")
        conditional = conditional.reindex(time_series["Step"])
        time_series[f"Conditional mean {column}"] = conditional["mean"].to_numpy()
        time_series[f"Conditional standard deviation {column}"] = conditional[
            "std"
        ].to_numpy()
        time_series[f"Conditional 95% CI lower {column}"] = conditional[
            "ci95_lower"
        ].to_numpy()
        time_series[f"Conditional 95% CI upper {column}"] = conditional[
            "ci95_upper"
        ].to_numpy()
    both_alive = (
        data.assign(_both=(data["Sheep"] > 0) & (data["Wolves"] > 0))
        .groupby("Step")["_both"]
        .sum()
    )
    time_series["Runs with both species alive"] = both_alive.to_numpy()
    for column in POPULATIONS:
        mean = time_series[f"Mean {column}"]
        time_series[f"Coefficient of variation {column}"] = time_series[
            f"Standard deviation {column}"
        ].div(mean.where(mean > 0))

    if "Grass" in data:
        grass = mean_confidence_interval(data, "Grass").set_index("Step")
        time_series["Mean Grass availability"] = grass["mean"].to_numpy()
        time_series["Standard deviation Grass availability"] = grass[
            "std"
        ].to_numpy()
        time_series["95% CI lower Grass availability"] = grass[
            "ci95_lower"
        ].to_numpy()
        time_series["95% CI upper Grass availability"] = grass[
            "ci95_upper"
        ].to_numpy()

    for event_column in (
        "Sheep births",
        "Sheep deaths",
        "Wolves births",
        "Wolves deaths",
    ):
        if event_column not in data:
            continue
        events = mean_confidence_interval(data, event_column).set_index("Step")
        time_series[f"Mean {event_column} per timestep"] = events["mean"].to_numpy()
        time_series[
            f"Standard deviation {event_column} per timestep"
        ] = events["std"].to_numpy()
        time_series[f"95% CI lower {event_column}"] = events["ci95_lower"].to_numpy()
        time_series[f"95% CI upper {event_column}"] = events["ci95_upper"].to_numpy()

    ratio_frames = []
    for _, run in data.groupby("Run ID", sort=True):
        ratio = run["Sheep"].div(run["Wolves"].where(run["Wolves"] > 0))
        ratio_frames.append(pd.Series(ratio.to_numpy(), index=run["Step"].to_numpy()))
    ratios = pd.concat(ratio_frames, axis=1)
    time_series["Mean sheep-to-wolf ratio"] = ratios.mean(axis=1).to_numpy()
    time_series["Standard deviation sheep-to-wolf ratio"] = ratios.std(
        axis=1, ddof=1
    ).to_numpy()
    ratio_count = ratios.count(axis=1)
    ratio_margin = pd.Series(np.nan, index=ratios.index, dtype="float64")
    valid = ratio_count > 1
    ratio_margin.loc[valid] = (
        t.ppf(0.975, ratio_count[valid] - 1)
        * ratios.std(axis=1, ddof=1)[valid]
        / np.sqrt(ratio_count[valid])
    )
    time_series["95% CI lower sheep-to-wolf ratio"] = (
        ratios.mean(axis=1) - ratio_margin
    ).to_numpy()
    time_series["95% CI upper sheep-to-wolf ratio"] = (
        ratios.mean(axis=1) + ratio_margin
    ).to_numpy()
    time_series["Runs with defined sheep-to-wolf ratio"] = ratio_count.to_numpy()

    aggregate_rows = []

    def add_statistic(
        metric: str,
        statistic: str,
        values: Iterable[float],
        confidence_interval: bool = True,
    ) -> None:
        sample = pd.Series(values, dtype="float64").dropna()
        if statistic == "mean":
            value = sample.mean() if len(sample) else np.nan
            _, lower, upper, count = _ci_for_values(sample)
        elif statistic == "median":
            value = sample.median()
            lower, upper, count = np.nan, np.nan, len(sample)
        elif statistic == "standard deviation":
            value = sample.std(ddof=1)
            lower, upper, count = np.nan, np.nan, len(sample)
        else:
            raise ValueError(f"Unsupported statistic: {statistic}")
        if not confidence_interval:
            lower, upper = np.nan, np.nan
        aggregate_rows.append(
            {
                "Metric": metric,
                "Statistic": statistic,
                "Value": value,
                "Runs": count,
                "95% CI lower": lower,
                "95% CI upper": upper,
            }
        )

    for column in POPULATIONS:
        for label, per_run_column in (
            ("final population", f"Final {column}"),
            ("time-averaged population", f"Mean {column} population"),
            (
                "maximum population",
                f"Maximum {column} population",
            ),
            (
                "population standard deviation over time",
                f"{column} population standard deviation over time",
            ),
        ):
            values = per_run[per_run_column]
            for statistic in ("mean", "median", "standard deviation"):
                add_statistic(f"{column} {label}", statistic, values)

        events = per_run[f"{column} extinction timestep"].dropna()
        add_statistic(
            f"{column} extinction time among extinct runs",
            "mean",
            events,
            confidence_interval=False,
        )
        add_statistic(
            f"{column} extinction time among extinct runs",
            "median",
            events,
            confidence_interval=False,
        )

    run_count = len(per_run)
    outcome_flags = {
        "Sheep extinct": ~per_run["Sheep survives to final timestep"],
        "Wolves extinct": ~per_run["Wolves survives to final timestep"],
        "Both species extinct": (
            ~per_run["Sheep survives to final timestep"]
            & ~per_run["Wolves survives to final timestep"]
        ),
        "Both species survive to final timestep": per_run[
            "Both species survive to final timestep"
        ],
    }
    for label, flags in outcome_flags.items():
        successes = int(flags.sum())
        lower, upper = _wilson_interval(successes, run_count)
        aggregate_rows.append(
            {
                "Metric": label,
                "Statistic": "run count",
                "Value": successes,
                "Runs": run_count,
                "95% CI lower": np.nan,
                "95% CI upper": np.nan,
            }
        )
        aggregate_rows.append(
            {
                "Metric": label,
                "Statistic": "percentage",
                "Value": successes / run_count * 100 if run_count else np.nan,
                "Runs": run_count,
                "95% CI lower": lower * 100 if run_count else np.nan,
                "95% CI upper": upper * 100 if run_count else np.nan,
            }
        )

    long_term = _long_term_summary(data)
    for species in POPULATIONS:
        temporal_cv = per_run[f"{species} population standard deviation over time"].div(
            per_run[f"Mean {species} population"].where(
                per_run[f"Mean {species} population"] > 0
            )
        )
        add_statistic(
            f"{species} coefficient of variation over time", "mean", temporal_cv
        )

    if "Run duration seconds" in per_run:
        for statistic in ("mean", "median", "standard deviation"):
            add_statistic(
                "simulation runtime seconds",
                statistic,
                per_run["Run duration seconds"],
                confidence_interval=statistic == "mean",
            )

    metadata = pd.DataFrame(
        [
            {
                "Runs": run_count,
                "First timestep": int(data["Step"].min()),
                "Final timestep": last_step,
                "Energy distribution data available": False,
                "Energy distribution limitation": (
                    "Raw results contain aggregate energy values only; "
                    "individual animal energy samples are unavailable."
                ),
                "Extinction time summary limitation": (
                    "Extinction-time mean and median are descriptive among "
                    "extinct runs only; use Kaplan-Meier survival summaries "
                    "for right-censored comparisons."
                ),
                "Birth/death event data available": all(
                    f"{species} {event}" in data
                    for species in POPULATIONS
                    for event in ("births", "deaths")
                ),
            }
        ]
    )
    survival_rows = []
    both = data[["Run ID", "Seed", "Step", "Sheep", "Wolves"]].copy()
    both["Both species"] = ((both["Sheep"] > 0) & (both["Wolves"] > 0)).astype(int)
    for metric in SURVIVAL_METRICS:
        curve_data = both if metric == "Both species" else data
        curve = kaplan_meier_summary(curve_data, metric)
        curve.insert(0, "Species", metric)
        if "Configuration" in data:
            curve.insert(0, "Configuration", data["Configuration"].iloc[0])
        else:
            curve.insert(0, "Configuration", "baseline")
        survival_rows.append(curve)
    return {
        "per_run_summary": per_run,
        "aggregate_statistics": pd.DataFrame(aggregate_rows),
        "time_series_summary": time_series,
        "long_term_trends": long_term,
        "survival_curves": pd.concat(survival_rows, ignore_index=True),
        "analysis_metadata": metadata,
    }


def write_analysis_outputs(data: pd.DataFrame, output_dir: Path) -> dict[str, pd.DataFrame]:
    """Write all derived CSV tables without modifying the source simulation data."""
    tables = build_analysis_tables(data)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output_dir / f"{name}.csv", index=False)
    return tables


def kaplan_meier_summary(data: pd.DataFrame, column: str) -> pd.DataFrame:
    """Calculate a discrete Kaplan-Meier curve and Greenwood log-log 95% CI."""
    observations = extinction_summary(data, column)
    final_step = int(observations["last_step"].max())
    duration = observations["extinction_time"].where(
        observations["extinct"], observations["last_step"]
    )
    survival = 1.0
    greenwood_sum = 0.0
    event_steps = observations.loc[observations["extinct"], "extinction_time"]
    steps = sorted({0, final_step, *(int(step) for step in event_steps)})
    rows = []
    for step in steps:
        at_risk = int((duration >= step).sum())
        events = int(
            (
                observations["extinct"]
                & (observations["extinction_time"] == step)
            ).sum()
        )
        if at_risk and events:
            survival *= 1 - events / at_risk
            if at_risk > events:
                greenwood_sum += events / (at_risk * (at_risk - events))

        if survival <= 0:
            lower = upper = 0.0
        elif survival >= 1 or greenwood_sum == 0:
            lower = upper = survival
        else:
            log_log_survival = np.log(-np.log(survival))
            standard_error = np.sqrt(greenwood_sum) / abs(np.log(survival))
            lower = np.exp(
                -np.exp(log_log_survival + 1.959963984540054 * standard_error)
            )
            upper = np.exp(
                -np.exp(log_log_survival - 1.959963984540054 * standard_error)
            )
        rows.append(
            {
                "Step": step,
                "Survival probability": survival,
                "Survival percentage": survival * 100,
                "95% CI lower": lower,
                "95% CI upper": upper,
                "Number at risk": at_risk,
                "Extinctions at timestep": events,
            }
        )
    return pd.DataFrame(rows)
