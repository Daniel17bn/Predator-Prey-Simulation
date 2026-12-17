# EXP-00_run_duration: Choosing a standard run duration

**Status: Completed.** The results informed the standard duration for future experiments.

## Research question

How many simulation steps are needed for population trends and extinction outcomes to become clear and reasonably stable?

## Setup

The configurations use the same baseline settings and random seed list but stop after different numbers of steps. `max_steps` is a run-length setting, not a model parameter. Each duration was run 30 times. The default `baseline` configuration runs for 5,000 steps; the other duration limits are listed in `config.json`.

The experiment was run from `wolf_sheep_env/` with:

```powershell
python run_simulation.py --experiment-id EXP-00_run_duration --config-file experiments/EXP-00_run_duration/config.json
```

## Results

Population levels were broadly similar after the early part of the runs. The 2,500- and 5,000-step runs also had the same number of extinctions. The longer runs showed a few more late extinctions. In one run, the sheep went extinct at step 7,376 and the wolves at step 7,562.

## Conclusion

I chose **5,000 steps as the baseline** for general experiments. This gives the simulation time to get past its early changes without making every run as long as 10,000 steps. I will use the same step limit for all settings in each comparison.

For a study specifically about long-term survival or extinction, I would use **10,000 steps** for all settings being compared, since a 5,000-step run can miss late extinctions. I can use 2,500 steps for quick checks, but not as the main duration for final comparisons.
