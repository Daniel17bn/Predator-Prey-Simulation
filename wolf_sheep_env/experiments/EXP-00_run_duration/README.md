# EXP-00_run_duration: Choosing a standard run duration

**Status: Planned.** Run this experiment before adopting a standard duration for future experiments.

The configurations use the same baseline settings and seed list but stop after different numbers of steps. `max_steps` in this config is a run-length setting, not a model parameter.

Run from `wolf_sheep_env/`:

```powershell
python run_simulation.py --experiment-id EXP-00_run_duration --config-file experiments/EXP-00_run_duration/config.json
```

The default `baseline` configuration runs for 5,000 steps. Other duration limits are in `config.json`. Compare their population trajectories and outcomes before deciding the standard duration.
