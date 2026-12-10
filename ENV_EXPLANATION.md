# Wolf-Sheep Simulation

This document explains the rules and structure of the Wolf-Sheep simulation.
The implementation is in the `wolf_sheep_env` package.

## Files

- `parameters.py` contains the default configuration values.
- `agents.py` defines sheep, wolves, and grass patches.
- `model.py` creates the grid, runs the timestep rules, and collects model data.
- `app.py` creates the Solara visualization.
- `run_simulation.py` runs reproducible headless experiments.
- `plot_results.py` analyzes experiment CSV data and generates figures.
- `analysis.py` calculates reusable per-run, aggregate, conditional, and
  right-censored survival statistics.
- `configs.json` lists example parameter configurations for vision experiments.
- `test_model.py` and `test_run_simulation.py` cover model behavior and experiment
  outputs.

## Parameters

The current default values in `parameters.py` are:

| Parameter                 |      Value | Meaning                                |
| ------------------------- | ---------: | -------------------------------------- |
| `GRID_WIDTH`              |         20 | Grid width                             |
| `GRID_HEIGHT`             |         20 | Grid height                            |
| `INITIAL_SHEEP`           |        300 | Sheep at the beginning                 |
| `INITIAL_WOLVES`          |         20 | Wolves at the beginning                |
| `GRASS_ENABLED`           |     `True` | Whether grass is created and eaten     |
| `INITIAL_GRASS_PATCHES`   |        300 | Grass patches at the beginning         |
| `GRASS_REGROWTH_TIME`     |         20 | Timesteps before eaten grass regrows   |
| `RANDOM_SEED`             |         45 | Default random seed                    |
| `EXPERIMENT_NAME`         | `Baseline` | Optional custom experiment folder name |
| `NUMBER_OF_RUNS`          |         30 | Number of runs per configuration       |
| `MAX_STEPS`               |      5,000 | Maximum timesteps per run              |
| `VISION_ENABLED`          |    `False` | Whether animals use vision             |
| `SHEEP_VISION_RADIUS`     |          2 | Sheep vision radius                    |
| `WOLF_VISION_RADIUS`      |          2 | Wolf vision radius                     |
| `SHEEP_REPRODUCE`         |       0.08 | Sheep reproduction probability         |
| `WOLF_REPRODUCE`          |      0.003 | Wolf reproduction probability          |
| `SHEEP_STARTING_ENERGY`   |         45 | Initial sheep energy                   |
| `WOLF_STARTING_ENERGY`    |         35 | Initial wolf energy                    |
| `ENERGY_COST_PER_STEP`    |          2 | Energy lost once per timestep          |
| `ENERGY_FROM_FOOD_SHEEP`  |         40 | Energy gained from one grass patch     |
| `ENERGY_FROM_FOOD_WOLF`   |          6 | Energy gained from one consumed sheep  |
| `MIN_ENERGY_TO_REPRODUCE` |         90 | Minimum energy required to reproduce   |

The model also accepts these values through `WolfSheepScenario`, which provides
runtime parameter overrides for experiments.

## Grid and initial setup

The model creates a 20 by 20 toroidal grid. Coordinates wrap independently,
so movement past an edge continues on the opposite edge.

With the default configuration, the model creates 300 grass patches on 300
distinct random cells. `random.sample()` prevents repeated grass cells. Grass
starts in a random grown or regrowing state; regrowing patches begin with a
countdown between 1 and `grass_regrowth_time`.

Sheep and wolves are placed independently at random cells, so multiple agents
may occupy the same cell.

When initial wolves are created, speeds 1, 2, and 3 are represented at least
once while there are three or more wolves. For larger populations, additional
wolves receive random speeds. Wolf and sheep offspring inherit their parent's
speed.

The model checks scenario values and rejects invalid ones, including
negative populations, negative starting energy, negative energy costs, invalid
reproduction probabilities, non-positive grass regrowth, and grass counts
outside the available grid.

## Animals

`Animal` is the shared base class for `Sheep` and `Wolf`. Every animal stores:

- `energy`
- `p_reproduce`
- `energy_from_food`
- `cell`
- `speed`
- `has_eaten`

### Speed

Each newly created animal receives a random speed of 1, 2, or 3 unless a
specific initial speed or inherited speed is supplied. Speed remains constant
throughout the animal's lifetime.

The movement schedule is:

| Round | Animals that move             |
| ----- | ----------------------------- |
| 1     | Speed 3                       |
| 2     | Speed 2 and speed 3           |
| 3     | Speed 1, speed 2, and speed 3 |

Therefore, speed 1 moves once per timestep, speed 2 moves twice, and speed 3
moves three times. Speed does not add any extra energy cost.

In every movement round, an eligible animal chooses one of the eight
Moore-neighborhood directions when no relevant target is visible or vision is
disabled. Diagonal movement counts as one move.

### Eating state

`has_eaten` indicates whether an animal has eaten during the current
timestep. The model resets this value for all animals at the beginning of each
timestep.

Eating state only prevents another grass meal or wolf meal in the same
timestep. An animal can continue moving after eating.

## Grass patches

Each `GrassPatch` is a fixed Mesa agent attached to one cell. It stores:

- `fully_grown`
- `grass_regrowth_time`
- `food_energy`
- `energy`

Fully grown grass is displayed green and regrowing grass brown.

When sheep consume a patch:

1. `fully_grown` becomes `False`.
2. Grass energy becomes zero.
3. A regrowth event is scheduled.

After the configured countdown, the patch becomes fully grown and restores
its configured `food_energy`. The number of grass patches stays fixed during
the simulation.

## Timestep structure

`WolfSheep.step()` executes each timestep using an initial snapshot of the
living sheep and wolves:

1. Reset `has_eaten`.
2. Run movement Round 1.
3. Resolve grass consumption and predation.
4. Run movement Round 2.
5. Resolve grass consumption and predation.
6. Run movement Round 3.
7. Resolve grass consumption and predation.
8. Apply the per-timestep energy cost.
9. Remove animals with negative energy.
10. Apply reproduction.
11. Collect model data.

## Simultaneous movement

`_move_round()` performs movement in two phases:

1. Every eligible animal chooses a destination based on its current cell.
2. All destinations are applied after all choices are collected.

This prevents an animal processed later in the round from observing another
animal's already-updated position. Agents that die or are removed have
`cell is None` and are skipped.

## Vision

Vision is disabled by default and can be enabled globally with
`VISION_ENABLED`. Sheep and wolves use their independently configurable
`SHEEP_VISION_RADIUS` and `WOLF_VISION_RADIUS`. Target visibility uses
Euclidean distance with toroidal boundary handling; a target outside the
animal's radius is not detected.

At each scheduled movement decision, animals inspect current positions:

- Sheep detect wolves and fully grown grass. If any wolves are visible, sheep
  choose a neighboring cell that maximizes distance from the nearest visible
  wolf. Predator avoidance takes priority over grass.
- If no wolf is visible, sheep move toward the nearest visible, fully grown
  grass patch.
- Wolves detect sheep and move toward the nearest visible sheep.
- If no relevant target is visible, the existing random-neighbor movement is
  used.

If several targets share the minimum distance, the model's seeded random
generator selects among them. Tied movement choices are also resolved using
that generator. This preserves reproducibility with a fixed seed. Vision is
recomputed for each animal in every movement round: all decisions in a round
use the same pre-movement grid state, and the next round sees the positions
after the previous round has completed.

Vision changes movement direction only. It does not change energy costs,
reproduction, speed, or inherited traits. Detecting grass does not allow remote
feeding: sheep must reach a patch's cell to consume it. With vision disabled,
animals use the existing random-neighbor movement behavior.

## Grass consumption

After every movement round, the model inspects every cell. If grown grass and
eligible sheep share a cell:

1. Grass energy is divided equally among sheep that have not eaten.
2. Each sheep receives one equal share.
3. Each eligible sheep is marked as having eaten.
4. The patch is consumed once and begins regrowing.

For example, a 50-energy patch shared by two eligible sheep gives each sheep
25 energy.

## Predation

After each movement round, wolves and sheep on the same cell are considered.
Wolves that already ate are excluded, but wolves that did not move during the
current round remain eligible.

If there are at least as many sheep as wolves, each eligible wolf consumes one
different randomly selected sheep and receives the configured wolf food energy.

If prey is scarcer than wolves, all living sheep in the cell are consumed.
Their combined configured food energy is divided equally among all eligible
wolves. Each sheep is removed at most once.

## Energy, death, and reproduction

Movement speed does not change energy use. Every living animal loses
`ENERGY_COST_PER_STEP` once after all movement rounds.

An animal is removed when its energy is below zero. Removal sets `cell` to
`None`, preventing it from interacting further.

After energy costs, a living animal may reproduce when:

1. Its energy is at least `MIN_ENERGY_TO_REPRODUCE`.
2. A random reproduction check succeeds.

Reproduction splits the parent's current energy equally: the parent keeps one
half and the offspring receives the other half. The offspring inherits the
parent's reproduction probability, food-energy value, cell, and speed.

Because reproduction uses the timestep's initial snapshot, offspring do not
move or interact until the next timestep.

## Data collection

Mesa's `DataCollector` records:

- Total wolves
- Total sheep
- Total and average wolf energy
- Total and average sheep energy
- Speed-1, speed-2, and speed-3 sheep counts
- Speed-1, speed-2, and speed-3 wolf counts
- Fully grown grass patches
- Available grass energy

The speed measurements show how the population's movement-speed distribution
changes as animals die and reproduce.

## Visualization

`app.py` displays the model using Solara and Matplotlib:

- Wolves are red circles.
- Sheep are cyan circles.
- Fully grown grass is green squares.
- Regrowing grass is brown squares.

The page also contains population and energy plots, a speed-distribution plot,
and a command console. Rendering is intentionally separate from the headless
experiment runner because browser rendering adds overhead.

## Headless experiments

`run_simulation.py` provides reproducible, headless simulation experiments.
By default it uses:

- `NUMBER_OF_RUNS` runs per configuration
- `MAX_STEPS` timesteps per run
- `RANDOM_SEED` as the master seed
- deterministic, distinct seeds for every run

These experiment defaults are defined with the other defaults in
`parameters.py`. The command-line options `--master-seed` and `--max-steps`
can override the corresponding defaults for one invocation. A per-configuration
JSON entry can also override `max_steps` to give that configuration a different
run duration.

Every configuration uses the same seeds, making the effect of parameter
overrides easier to compare. `run_one_simulation()` runs one seeded
configuration, and `run_experiment()` combines all configurations into one
experiment. By default, `EXPERIMENT_NAME` in `parameters.py` sets the output
folder name (currently `Baseline`). Set it to `None` or pass
`experiment_name=None` to use a UTC timestamped name. A custom name is used
after the `experiment_` prefix. Repeating a run with the same custom name
creates a new folder with a numeric suffix (for example,
`experiment_Baseline_01`). Passing `--experiment-id` uses that exact folder
name; if it already exists, the run stops with an error instead of overwriting
the previous results.

The runner creates a non-conflicting directory below `simulation_output/`:

- `raw/simulation_results.csv`: one row of model observations for every step
- `metadata.json`: seeds, parameters, configurations, and output metadata
- `figures/`: generated statistical figures
- `analysis/`: derived per-run, aggregate, time-series, and long-term CSV files

The CSV includes the run ID, seed, timestep, configuration name, collected
model metrics (including event-level births and deaths), and the parameters
used for that run. Analysis leaves this source CSV unchanged and writes derived
results to `analysis/` and `figures/`.

## Configuration comparison

`configs.json` is a user-editable JSON file that defines named parameter
overrides. A configuration can change one or more supported scenario
parameters while all unlisted parameters retain their default values.
The experiment runner controls the `rng` value by assigning a different seed to
each run, so `rng` should not be included in a configuration override.

The included file currently compares no-vision baseline behavior with vision
enabled at different sheep and wolf radii. JSON entries may also include
`max_steps` to set the timestep limit for that configuration. Users can add,
remove, or modify entries to create their own experiment configurations.

The runner always includes a `baseline` configuration with the default
parameters. Unknown configuration names or parameter keys are rejected before
an experiment begins. Configuration names must be non-empty, trimmed strings
and cannot be named `baseline`.

## Statistical plots

`plot_results.py` reads the experiment CSV and produces analyses for each
configuration and for configuration comparison.

The plots include:

- Unconditional population means and 95% confidence intervals across runs
- Individual population trajectories colored by random seed
- Population means conditional on species survival, with variability and
  surviving-run counts
- Long-term population means across the 1000–2000, 2000–3000, 3000–4000, and
  4000–5000 timestep periods
- Predator-prey phase-space plots
- Population fluctuations
- Population standard deviations and coefficients of variation over time
- Run-level extinction/coexistence counts, extinction-time distributions, and
  Kaplan-Meier survival curves with numbers at risk
- Population persistence thresholds
- Grass availability and grass versus population relationships
- Sheep-to-wolf population ratios where wolf populations are nonzero
- Birth and death event rates when the raw data contains event records
- Sheep and wolf speed distributions
- Total energy, average energy, and speed-count plots
- Final population box plots across configurations
- Mean population trajectories overlaid by configuration

The plotting module saves PNG files at 300 DPI. Analysis CSVs include a
per-run summary, aggregate experiment statistics, a per-timestep summary,
long-term trends, and metadata describing available data. Confidence intervals
for means use a two-sided Student-t interval across independent simulation
runs; extinct populations remain zero in unconditional statistics.
Extinction-time means and medians are descriptive summaries among extinct runs
only and have no confidence intervals; use the Kaplan-Meier curves for
comparisons that account for runs surviving to the final timestep (right
censoring).

The current raw format contains aggregate animal energy measurements, not
individual energy samples, so individual-energy histograms are not generated.
Older experiment CSVs also lack event-level birth/death counts; these counts
are recorded for new runs and are not inferred from net population changes.

Trajectory plots show individual runs together with the across-run mean and,
where applicable, a 95% confidence interval. Configuration comparison plots
overlay the mean trajectory for each named configuration and summarize final
values. Because the supplied plot snapshots include different outcomes and
parameter configurations, interpret each set alongside its experiment's
`metadata.json` and `configuration_comparison_summary.csv`; a plot alone does
not identify all run settings.

## Running the model and planned experiments

Start the interactive model from `wolf_sheep_env/` with:

```powershell
solara run app.py
```

Experiment protocols live in `experiments/`. Each `EXP-XX_name/` folder has a
`README.md` describing its purpose and status, an `experiment_notes.md` for the
protocol and results record, and a `config.json` containing named parameter
overrides. The roadmap is in `experiments/experiment_overview.md`. These
experiments are planned until their simulations have been run and analyzed.

From `wolf_sheep_env/`, run an experiment by passing both its exact ID and its
config file. For example, EXP-00 compares run durations:

```powershell
..\.venv\Scripts\python.exe .\run_simulation.py --experiment-id EXP-00_run_duration --config-file .\experiments\EXP-00_run_duration\config.json
```

Or run the grass-regrowth experiment:

```powershell
..\.venv\Scripts\python.exe .\run_simulation.py --experiment-id EXP-02_grass_regrowth --config-file .\experiments\EXP-02_grass_regrowth\config.json
```

Use the corresponding folder name and `config.json` for another experiment.
The runner always adds a `baseline` configuration, including when a config
file is empty. In EXP-00 the baseline uses the default 5,000 steps, while the
other configurations override `max_steps` with the durations in its JSON file.
The runner saves results under `simulation_output/EXP-XX_name/`, and refuses
to overwrite an existing exact-ID folder. Give a repeated run a new ID and
record it in that experiment's notes.

Check an experiment's `README.md` before running it: some are planned with
special requirements. EXP-08, for example, needs evolutionary mechanics that
the current model does not implement, so its config would only run a baseline.
For EXP-10, use and document a distinct experiment ID for each master-seed
block.

Defaults for `NUMBER_OF_RUNS`, `MAX_STEPS`, and `RANDOM_SEED` are centralized in
`parameters.py`. `--max-steps 10000` and `--master-seed 123` override the latter
two for one invocation. A JSON configuration can set `max_steps` per
configuration; `NUMBER_OF_RUNS` is changed in `parameters.py`.

The top-level `configs.json` is a general example configuration file. For the
planned experiment workflow, use the config file in the corresponding
`experiments/EXP-XX_name/` folder so the settings and output ID match that
experiment.

The runner prints the output directory after saving raw data, metadata,
analysis tables, and plots. To regenerate analysis and plots from an existing
output without rerunning the simulation, pass its directory to
`plot_results.py`:

```powershell
..\.venv\Scripts\python.exe .\plot_results.py .\simulation_output\EXP-00_run_duration
```
