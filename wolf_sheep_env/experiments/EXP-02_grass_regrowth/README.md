# EXP-02_grass_regrowth: Influence of grass regeneration

**Status: Planned.** Previous simulation outputs were deleted; this experiment currently has no results.

Edit `experiment_notes.md` as the protocol and results record. `config.json` maps configuration names to parameter overrides; the runner always adds its current default baseline.

Execute from `wolf_sheep_env/`:

```powershell
python run_simulation.py --experiment-id EXP-02_grass_regrowth --config-file experiments/EXP-02_grass_regrowth/config.json
```

The command creates `simulation_output/EXP-02_grass_regrowth/` and refuses to overwrite an existing output folder. Inspect `metadata.json`, `raw/simulation_results.csv`, `analysis/`, and `figures/` after execution. Configuration values are planned comparisons, not findings.


