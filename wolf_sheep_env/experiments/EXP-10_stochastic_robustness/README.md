# EXP-10: Robustness and stochastic variation

**Status: Planned.** The empty configuration mapping means the runner will use only the standard baseline. The runner defaults to 30 independent runs and supports `--master-seed` so robustness can be assessed across recorded seed lists.

Use a distinct experiment ID for each master-seed block (for example a documented suffix) because the runner refuses to overwrite an existing output folder. Record each block's ID, master seed, and seed list in `experiment_notes.md`, then analyze the combined blocks without changing the saved source data.

