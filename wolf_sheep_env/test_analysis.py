import numpy as np
import pandas as pd
import pytest
from analysis import (
    build_analysis_tables,
    build_factorial_comparison_tables,
    kaplan_meier_summary,
    mean_confidence_interval,
)


def small_experiment():
    rows = []
    populations = {
        1: {"Seed": 101, "Sheep": [2, 0, 0], "Wolves": [1, 0, 0]},
        2: {"Seed": 202, "Sheep": [4, 2, 2], "Wolves": [3, 0, 0]},
    }
    for run_id, run in populations.items():
        for step, (sheep, wolves) in enumerate(zip(run["Sheep"], run["Wolves"])):
            rows.append(
                {
                    "Run ID": run_id,
                    "Seed": run["Seed"],
                    "Step": step,
                    "Sheep": sheep,
                    "Wolves": wolves,
                    "Grass": 5,
                }
            )
    return pd.DataFrame(rows)


def test_mean_confidence_interval_uses_independent_runs_and_t_critical_value():
    data = small_experiment()

    summary = mean_confidence_interval(data, "Sheep")

    step_zero = summary.loc[summary["Step"] == 0].iloc[0]
    expected_margin = 12.7062047364 * np.std([2, 4], ddof=1) / np.sqrt(2)
    assert step_zero["count"] == 2
    assert step_zero["ci95"] == pytest.approx(expected_margin)


def test_analysis_includes_extinct_zeros_and_reports_survivors_and_ratio():
    tables = build_analysis_tables(small_experiment())
    series = tables["time_series_summary"].set_index("Step")
    runs = tables["per_run_summary"]
    extinction_stats = tables["aggregate_statistics"].loc[
        lambda stats: stats["Metric"] == "Sheep extinction time among extinct runs"
    ]

    assert series.loc[2, "Mean Sheep"] == 1
    assert series.loc[2, "Surviving Sheep runs"] == 1
    assert series.loc[2, "Runs with both species alive"] == 0
    assert series.loc[2, "Runs with defined sheep-to-wolf ratio"] == 0
    assert np.isnan(series.loc[2, "Mean sheep-to-wolf ratio"])
    assert runs.loc[0, "Sheep extinction timestep"] == 1
    assert np.isnan(runs.loc[1, "Sheep extinction timestep"])
    assert runs["Both species survive to final timestep"].sum() == 0
    assert extinction_stats["95% CI lower"].isna().all()
    assert extinction_stats["95% CI upper"].isna().all()
    assert tables["analysis_metadata"].loc[
        0, "Extinction time summary limitation"
    ].startswith("Extinction-time mean and median are descriptive")


def test_survival_curve_uses_extinction_events_and_correct_risk_set():
    data = small_experiment()

    survival = kaplan_meier_summary(data, "Sheep").set_index("Step")

    assert survival.loc[0, "Survival percentage"] == 100
    assert survival.loc[1, "Extinctions at timestep"] == 1
    assert survival.loc[1, "Survival percentage"] == 50
    assert survival.loc[2, "Number at risk"] == 1
    assert 0 <= survival.loc[1, "95% CI lower"] <= 0.5
    assert 0.5 <= survival.loc[1, "95% CI upper"] <= 1


def test_analysis_saves_coexistence_survival_and_run_duration():
    tables = build_analysis_tables(small_experiment())

    both_survival = tables["survival_curves"].loc[
        lambda curve: curve["Species"] == "Both species"
    ].set_index("Step")
    runs = tables["per_run_summary"]

    assert both_survival.loc[1, "Survival percentage"] == 0
    assert both_survival.loc[1, "Number at risk"] == 2
    assert runs["Coexistence ended timestep"].tolist() == [1, 1]
    assert runs[
        "Coexistence duration (steps; capped at horizon)"
    ].tolist() == [1, 1]


def test_factorial_comparisons_use_shared_seed_paired_differences():
    rows = []
    cells = {
        (100, 5): [True, False, True],
        (200, 5): [False, False, False],
        (100, 10): [True, True, False],
        (200, 10): [True, False, False],
    }
    for cell_index, ((grass, regrowth), outcomes) in enumerate(cells.items()):
        for seed, survives in enumerate(outcomes, 1):
            for step in (0, 1):
                alive = survives or step == 0
                rows.append(
                    {
                        "Run ID": cell_index * 10 + seed,
                        "Seed": seed,
                        "Step": step,
                        "Sheep": 1,
                        "Wolves": int(alive),
                        "Configuration": f"grass_{grass}_regrowth_{regrowth}",
                        "param_initial_grass_patches": grass,
                        "param_grass_regrowth_time": regrowth,
                    }
                )
    tables = build_factorial_comparison_tables(pd.DataFrame(rows))
    effects = tables["factorial_effects"]
    contrast = effects.loc[
        (effects["Factor"] == "initial_grass_patches")
        & (effects["Other factor level"] == 5)
        & (effects["Level A"] == 100)
        & (effects["Level B"] == 200)
        & (effects["Metric"] == "Both species survive (%)")
    ].iloc[0]

    assert len(tables["factorial_cell_summary"]) == 4
    assert contrast["Paired runs"] == 3
    assert contrast["Difference (B minus A)"] == pytest.approx(-200 / 3)
    assert contrast["95% bootstrap CI lower"] <= contrast[
        "Difference (B minus A)"
    ] <= contrast["95% bootstrap CI upper"]


def test_analysis_rejects_nonzero_population_after_extinction():
    data = small_experiment()
    data.loc[(data["Run ID"] == 1) & (data["Step"] == 2), "Sheep"] = 1

    with pytest.raises(ValueError, match="after extinction"):
        build_analysis_tables(data)
