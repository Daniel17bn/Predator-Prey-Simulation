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
- `configs.json` lists example parameter configurations for grass-regrowth experiments.

## Parameters

The current default values in `parameters.py` are:

| Parameter                 |  Value | Meaning                               |
| ------------------------- | -----: | ------------------------------------- |
| `GRID_WIDTH`              |     20 | Grid width                            |
| `GRID_HEIGHT`             |     20 | Grid height                           |
| `INITIAL_SHEEP`           |    300 | Sheep at the beginning                |
| `INITIAL_WOLVES`          |     20 | Wolves at the beginning               |
| `GRASS_ENABLED`           | `True` | Whether grass is created and eaten    |
| `INITIAL_GRASS_PATCHES`   |    300 | Grass patches at the beginning        |
| `GRASS_REGROWTH_TIME`     |     20 | Timesteps before eaten grass regrows  |
| `RANDOM_SEED`             |     45 | Default random seed                   |
| `SHEEP_REPRODUCE`         |   0.08 | Sheep reproduction probability        |
| `WOLF_REPRODUCE`          |  0.003 | Wolf reproduction probability         |
| `SHEEP_STARTING_ENERGY`   |     45 | Initial sheep energy                  |
| `WOLF_STARTING_ENERGY`    |     35 | Initial wolf energy                   |
| `ENERGY_COST_PER_STEP`    |      2 | Energy lost once per timestep         |
| `ENERGY_FROM_FOOD_SHEEP`  |     40 | Energy gained from one grass patch    |
| `ENERGY_FROM_FOOD_WOLF`   |      6 | Energy gained from one consumed sheep |
| `MIN_ENERGY_TO_REPRODUCE` |     90 | Minimum energy required to reproduce  |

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
Moore-neighborhood directions. Diagonal movement counts as one move.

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

- 30 runs
- 5,000 timesteps per run
- `RANDOM_SEED` as the master seed
- deterministic, distinct seeds for every run

Every configuration uses the same seeds, making the effect of parameter
overrides easier to compare. `run_one_simulation()` runs one seeded
configuration, and `run_experiment()` combines all configurations into one
timestamped experiment.

The runner creates a non-conflicting directory below `simulation_output/`:

- `raw/simulation_results.csv`: one row of model observations for every step
- `metadata.json`: seeds, parameters, configurations, and output metadata
- `figures/`: generated statistical figures

The CSV includes the run ID, seed, timestep, configuration name, collected
model metrics, and the parameters used for that run.

## Configuration comparison

`configs.json` is a user-editable JSON file that defines named parameter
overrides. A configuration can change one or more supported scenario
parameters while all unlisted parameters retain their default values.
The experiment runner controls the `rng` value by assigning a different seed to
each run, so `rng` should not be included in a configuration override.

The included file currently compares grass regrowth times of 5, 10, 15, 25,
30, and 40 timesteps, but users can add, remove, or modify entries to create
their own experiment configurations.

The runner always includes a `baseline` configuration with the default
parameters. Unknown configuration names or parameter keys are rejected before
an experiment begins. Configuration names must be non-empty, trimmed strings
and cannot be named `baseline`.

## Statistical plots

`plot_results.py` reads the experiment CSV and produces analyses for each
configuration and for configuration comparison.

The plots include:

- Individual trajectories and means with 95% confidence intervals
- Predator-prey phase-space plots
- Population fluctuations
- Population variability and distribution summaries
- Extinction frequency and extinction-time distributions
- Population persistence thresholds
- Grass availability and grass versus population relationships
- Sheep and wolf speed distributions
- Total energy, average energy, and speed-count plots
- Final population box plots across configurations
- Mean population trajectories overlaid by configuration

The plotting module saves PNG files at 300 DPI. It also saves population
variability and persistence CSV summaries when applicable.

## Running the model

From the `wolf_sheep_env` directory:

```powershell
solara run app.py
```

Run the default headless experiment:

```powershell
..\.venv\Scripts\python.exe .\run_simulation.py
```

Run a configuration comparison from a JSON file:

```powershell
..\.venv\Scripts\python.exe .\run_simulation.py --config-file .\configs.json
```

The runner prints the experiment directory after the data and figures are
saved. Results can be visualized separately from an existing experiment:

```powershell
..\.venv\Scripts\python.exe .\plot_results.py
```
