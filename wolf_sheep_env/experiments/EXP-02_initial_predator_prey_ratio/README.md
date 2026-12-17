# EXP-02_initial_predator_prey_ratio: Initial predator-to-prey ratio

> Status: Planned until the simulation has been run and its outputs reviewed.

## Research question

How does the initial predator-to-prey ratio influence ecosystem persistence?

## Setup

The experiment compares five initial wolf-to-sheep ratios: 1:60, 1:30, 1:15, 2:15, and 1:5. The default baseline (20 wolves and 300 sheep, or 1:15) is included automatically; the other wolf counts are listed in `config.json`. Sheep remain fixed at 300, and only the initial wolf count changes.

Each setting will use 30 runs with shared seeds. Runs will last 10,000 steps because EXP-00 recommends this longer duration for studies of survival and extinction. Other model settings use their defaults.

Run from `wolf_sheep_env/`:

```powershell
python run_simulation.py --experiment-id EXP-02_initial_predator_prey_ratio --config-file experiments/EXP-02_initial_predator_prey_ratio/config.json --max-steps 10000
```

## Results

Complete after running the experiment and reviewing its outputs.

## Conclusion

Complete after reviewing the results.
