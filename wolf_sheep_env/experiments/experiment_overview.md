# BSP5 experimental roadmap

All experiments below are **planned** until their simulation output has been generated and analyzed. Experiments use 30 independent runs and shared seeds across comparable configurations. The current runner default is 5,000 steps, but EXP-00 will compare run durations to choose a standard. The runner records the actual seeds, effective settings, and Git commit in each output's `metadata.json`.

| ID | Planned experiment | Status | Historical output association |
|---|---|---|---|
| EXP-00 | Choose a standard run duration | Planned | None |
| EXP-01 | Baseline ecosystem behaviour | Planned | None; prior output was deleted. |
| EXP-02 | Influence of grass regeneration | Planned | None; prior output was deleted. |
| EXP-03 | Influence of initial grass availability | Planned | None identified |
| EXP-04 | Influence of initial predator–prey ratio | Planned | None identified |
| EXP-05 | Influence of sheep reproduction rate | Planned | None identified |
| EXP-06 | Influence of wolf reproduction rate | Planned | None identified |
| EXP-07 | Influence of energy constraints | Planned | None identified |
| EXP-08 | Evolutionary adaptation and selection | Planned | None identified |
| EXP-09 | Interaction between important parameters | Planned | None identified |
| EXP-10 | Robustness and stochastic variation | Planned | None identified |
| EXP-11 | Influence of vision | Planned | None identified |

Previous simulation outputs have been deleted. No experiment currently has generated results; all listed experiments are planned until their outputs are generated and analyzed.

## Output layout

New standardized runs are stored at `simulation_output/EXP-XX_name/`. The pipeline writes `raw/simulation_results.csv`, `metadata.json`, `analysis/` tables, and `figures/`. A `statistical_tests.csv` is not produced because the current analysis pipeline does not implement inferential configuration-comparison tests.

## Reading the output

Open `metadata.json` first to see the run settings: seeds, run length, parameter values, and configurations. It records how the experiment was set up.

`raw/simulation_results.csv` is the detailed data. Each row is one run at one timestep. It includes the sheep, wolf, and grass counts, energy totals and averages, births and deaths, speed counts, the seed, configuration, and run time. Use this file when you need the original observations.

### Analysis tables

| File | In simple terms |
|---|---|
| `analysis/per_run_summary.csv` | One row per simulation run. Shows each run's final, average, and largest animal populations, extinction times, survival status, and runtime. |
| `analysis/aggregate_statistics.csv` | A compact summary across runs: averages, medians, variation, confidence ranges, and how often species went extinct. |
| `analysis/time_series_summary.csv` | One row per timestep. Shows the average populations across runs, their spread and confidence ranges, how many runs still have each species, and other time-based measures. |
| `analysis/long_term_trends.csv` | Average populations in consecutive 1,000-step windows. Use it to see whether populations keep changing or become steadier later in the run. |
| `analysis/analysis_metadata.csv` | Notes about the data available to the analysis and its known limitations. |
| `figures/stability/population_variability.csv` | Numeric version of the average population and variation measures shown in the variability plot. |
| `figures/stability/population_persistence.csv` | For each run, the last timestep each animal population stayed above the small threshold used by this summary. |
| `figures/configuration_comparison/configuration_comparison_summary.csv` | Compares the final populations and extinction rates for each configuration. It is descriptive, not a significance test. |

For experiments with several configurations, each configuration has its own tables under `analysis/configurations/` and its own plots under `figures/configurations/`. Files under `configuration_comparison/` compare them. With only one configuration, tables go directly in `analysis/` and plots directly in `figures/`.

### Plots

| Folder and plot | What it shows |
|---|---|
| `population/*_individual_and_mean_trajectories.png` | Thin lines show each run; the bold line shows the average population over time. The shaded band shows uncertainty around that average. |
| `population/mean_population_trajectories.png` | Average sheep and wolf counts over time, with confidence bands. |
| `population/predator_prey_phase_space.png` | Each run's sheep and wolf counts plotted against each other. It helps show whether predator and prey numbers rise and fall together. |
| `population/population_fluctuations.png` | Step-to-step increases and decreases in sheep and wolf counts. |
| `population/*_conditional_population.png` | Average population among runs where that species is still alive, plus the number of surviving runs. This separates population size from extinction. |
| `population/long_term_population_trends.png` | Average sheep and wolf counts in consecutive 1,000-step windows. |
| `population/sheep_to_wolf_population_ratio.png` | The sheep-per-wolf ratio over time, and how many runs still have wolves so the ratio can be calculated. |
| `population/births_and_deaths.png` | Average births and deaths per step for sheep and wolves. |
| `environment/grass_availability.png` | Grass available over time, by run and on average. |
| `environment/sheep_vs_grass.png`, `wolves_vs_grass.png` | Animal counts compared with grass availability at each timestep. |
| `stability/population_distributions.png` | Box plots of each run's average population over its full duration. |
| `stability/population_variability.png` | How much populations vary between runs and how that variation changes over time. |
| `stability/extinction_frequency.png` | Counts and percentages of runs where sheep, wolves, or both went extinct, or both survived. Categories overlap when one species goes extinct. |
| `stability/extinction_times.png`, `sheep_extinction_times.png`, `wolves_extinction_times.png` | When extinctions occurred. Runs without an extinction are shown in the labels or survival plot rather than counted as extinction events. |
| `stability/species_survival_curves.png` | The share of runs where sheep, wolves, or both species remain alive as time passes. |
| `movement/sheep_speed_distribution.png`, `wolves_speed_distribution.png` | Counts of animals in each speed group over time. Despite the filenames, these are counts over time, not histograms of individual speeds. |
| `legacy_metrics/energy.png` | Total sheep, wolf, and grass energy over time. |
| `legacy_metrics/average_energy.png` | Average energy per sheep or wolf over time. |
| `legacy_metrics/speed_counts.png` | Average animal counts in each speed group over time. |
| `configuration_comparison/*_trajectories.png` | Average population over time for each configuration, with confidence bands. |
| `configuration_comparison/*_final_comparison.png` | Box plots comparing each configuration's final population. For different run lengths, each box uses that configuration's own final timestep. |

Plots and summary tables describe the simulation runs; they do not prove that a configuration caused a difference. The current pipeline does not calculate inferential tests between configurations.

## Running a future experiment

From `wolf_sheep_env/`, prepare the experiment's JSON configuration as a mapping of configuration names to parameter overrides, then run:

```powershell
python run_simulation.py --experiment-id EXP-00_run_duration --config-file experiments/EXP-00_run_duration/config.json
```

The runner always includes the default `baseline` and uses the same deterministic seed list for each configuration. It refuses to reuse an existing exact-ID output directory. Review the saved metadata and generated analysis before changing that experiment's status from Planned or documenting quantitative findings.

The configs in this roadmap are planned settings, not results. In particular EXP-08 describes a research direction that may require model-mechanics work; the current runner cannot create evolutionary adaptation by configuration alone.


