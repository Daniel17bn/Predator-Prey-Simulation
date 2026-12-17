import json

import pandas as pd
import pytest
from plot_results import load_results
from run_simulation import (
    create_experiment_directory,
    run_experiment,
    run_one_simulation,
)


def test_create_experiment_directory_uses_custom_name_and_avoids_collisions(tmp_path):
    first = create_experiment_directory(tmp_path, "named_run")
    second = create_experiment_directory(tmp_path, "named_run")

    assert first.name == "experiment_named_run"
    assert second.name == "experiment_named_run_01"


def test_create_experiment_directory_rejects_path_names(tmp_path):
    with pytest.raises(ValueError, match="experiment_name"):
        create_experiment_directory(tmp_path, "..\\outside")

    assert list(tmp_path.iterdir()) == []


def test_run_one_simulation_records_configuration_and_overrides():
    result = run_one_simulation(
        1,
        123,
        parameters={"initial_sheep": 5},
        configuration="fewer sheep",
        max_steps=0,
    )

    assert result.loc[0, "Configuration"] == "fewer sheep"
    assert result.loc[0, "Seed"] == 123
    assert result.loc[0, "param_initial_sheep"] == 5


def test_run_one_simulation_reports_completed_steps():
    progress_updates = []

    run_one_simulation(
        1,
        123,
        max_steps=5,
        progress_callback=progress_updates.append,
    )

    assert sum(progress_updates) == 5


def test_run_experiment_compares_configurations_with_shared_seeds(tmp_path, capsys):
    experiment_dir = run_experiment(
        output_root=tmp_path,
        number_of_runs=2,
        max_steps=1,
        configurations={"lower reproduction": {"sheep_reproduce": 0.02}},
        experiment_name="custom_test",
    )
    assert experiment_dir.name == "experiment_custom_test"

    results = load_results(experiment_dir)
    baseline_seeds = results.loc[
        results["Configuration"] == "baseline", "Seed"
    ].tolist()
    comparison_seeds = results.loc[
        results["Configuration"] == "lower reproduction", "Seed"
    ].tolist()

    assert comparison_seeds == baseline_seeds
    assert set(results["Configuration"]) == {"baseline", "lower reproduction"}
    assert results.loc[
        results["Configuration"] == "lower reproduction", "param_sheep_reproduce"
    ].eq(0.02).all()

    metadata = json.loads((experiment_dir / "metadata.json").read_text())
    assert metadata["configurations"]["baseline"] == {}
    assert metadata["configurations"]["lower reproduction"] == {
        "sheep_reproduce": 0.02
    }
    comparison_dir = experiment_dir / "figures" / "configuration_comparison"
    assert (comparison_dir / "configuration_comparison_summary.csv").exists()
    assert (comparison_dir / "sheep_trajectories.png").exists()
    assert (comparison_dir / "sheep_final_comparison.png").exists()
    assert (
        experiment_dir / "figures" / "configurations" / "01_baseline"
    ).is_dir()
    assert (experiment_dir / "analysis" / "survival_curves.csv").exists()
    per_configuration_survival = (
        experiment_dir
        / "analysis"
        / "configurations"
        / "01_baseline"
        / "survival_curves.csv"
    )
    assert per_configuration_survival.exists()
    comparison = pd.read_csv(
        comparison_dir / "configuration_comparison_summary.csv"
    )
    assert comparison["Final timestep"].eq(1).all()
    assert "Final mean 95% CI lower" in comparison
    assert "Both species survival 95% CI upper (%)" in comparison
    progress_output = capsys.readouterr().err
    assert "100%" in progress_output
    assert "config=lower reproduction" in progress_output
    assert "run=2/2" in progress_output
    assert "step=1/1" in progress_output


def test_run_experiment_rejects_unknown_parameters_before_creating_output(tmp_path):
    with pytest.raises(ValueError, match="Unknown parameters"):
        run_experiment(
            output_root=tmp_path,
            number_of_runs=1,
            max_steps=0,
            configurations={"invalid": {"not_a_parameter": 1}},
        )

    assert list(tmp_path.iterdir()) == []
