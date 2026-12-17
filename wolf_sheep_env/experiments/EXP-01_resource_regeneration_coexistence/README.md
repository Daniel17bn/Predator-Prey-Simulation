# EXP-01_resource_regeneration_coexistence: Resource regeneration and coexistence

> Status: Complete — 270 simulation runs analyzed (9 configurations × 30 paired seeds).

## Research question

How do initial grass availability and grass regrowth time affect the long-term coexistence of sheep and wolves?

The experiment tests whether either factor has a consistently beneficial effect, or whether coexistence depends on their combination. Coexistence is operationally defined as both animal populations being nonzero at the end of the 5,000-step run.

## Setup

The experiment crosses three initial grass levels (150, 300, and 400 patches) with three regrowth times (5, 20, and 40 steps). The default baseline (300 patches, 20-step regrowth) is the centre cell of this 3 × 3 design and is included automatically. Each of the nine configurations was run 30 times for 5,000 steps using the same set of per-run seeds, allowing paired comparisons between settings.

The world is 20 × 20, initially populated with 300 sheep and 20 wolves. Sheep and wolf reproduction probabilities are 0.08 and 0.003, respectively; sheep and wolf starting energies are 45 and 35. Vision is disabled. Only initial grass patches and grass regrowth time vary between configurations; the remaining model settings use the defaults. The recorded master seed is 45.

Run from `wolf_sheep_env/`:

```powershell
python run_simulation.py --experiment-id EXP-01_resource_regeneration_coexistence --config-file experiments/EXP-01_resource_regeneration_coexistence/config.json
```

The terminal progress bar shows the active configuration, run, and simulation step. The run metadata and seed list are recorded in `simulation_output/EXP-01_resource_regeneration_coexistence/metadata.json`.

## Results

### Both-species persistence at step 5,000

The 300-patch, 20-step baseline had the highest observed probability of both species surviving to the common endpoint: 20 of 30 runs (66.7%; 95% Wilson CI: 48.8–80.8%). The next-highest cell was 400 patches with 40-step regrowth (13/30, 43.3%; 27.4–60.8%). The lowest-resource settings were poor for coexistence at every regrowth time, and all three 5-step settings with 300 or 400 initial patches had zero runs with both species alive at the endpoint.

| Initial grass patches | Regrowth (steps) | Mean final grass | Mean final sheep | Mean final wolves | Both alive at step 5,000 (95% Wilson CI) |
|---:|---:|---:|---:|---:|---:|
| 150 | 5 | 132.0 | 52.3 | 0.8 | 3.3% (0.6–16.7%) |
| 150 | 20 | 11.6 | 131.4 | 0.1 | 3.3% (0.6–16.7%) |
| 150 | 40 | 50.8 | 48.2 | 0.0 | 0.0% (0.0–11.4%) |
| 300 | 5 | 300.0 | 0.0 | 0.0 | 0.0% (0.0–11.4%) |
| **300 (baseline)** | **20** | **41.8** | **138.5** | **5.4** | **66.7% (48.8–80.8%)** |
| 300 | 40 | 28.5 | 117.8 | 1.1 | 23.3% (11.8–40.9%) |
| 400 | 5 | 386.7 | 44.1 | 0.0 | 0.0% (0.0–11.4%) |
| 400 | 20 | 286.0 | 52.0 | 3.3 | 26.7% (14.2–44.4%) |
| 400 | 40 | 10.0 | 150.8 | 2.4 | 43.3% (27.4–60.8%) |

Final population and grass values are arithmetic means across all 30 runs, including zeros after extinction. They describe endpoint abundance, not abundance conditional on survival. The table’s Wilson intervals are uncertainty intervals for the proportion of runs with both species present.

### Interpretation

- **The effect of regrowth depends on starting grass.** At 300 patches, observed coexistence was 0% with 5-step regrowth, 66.7% with 20-step regrowth, and 23.3% with 40-step regrowth. At 400 patches, the corresponding proportions were 0%, 26.7%, and 43.3%. Thus, neither faster nor slower regeneration was uniformly better.
- **Starting with only 150 patches was insufficient for reliable coexistence in this design.** Only one of 30 runs ended with both species alive at either 5- or 20-step regrowth, and none did at 40-step regrowth. Sheep often remained while wolves disappeared: wolf extinction was 93.3%, 96.7%, and 100% in those three cells, respectively.
- **More initial grass did not guarantee persistence.** With 5-step regrowth, no run at 300 or 400 patches retained both animals to step 5,000. The 400/5 setting still averaged 386.7 grass patches at the endpoint, but wolves were extinct in every run. Resource abundance by itself therefore does not explain coexistence in this model.
- **The baseline was a strong observed setting, not a universal optimum.** At 400 patches, moving from 20- to 40-step regrowth increased observed coexistence from 26.7% to 43.3%; the paired estimated difference was +16.7 percentage points (95% paired-bootstrap CI: −6.7 to +40.0), which is compatible with no difference. At 300 patches, changing from 5- to 20-step regrowth raised coexistence by 66.7 points (95% paired-bootstrap CI: +50.0 to +83.3). The pattern is consistent with an interaction, but the per-cell sample size is modest.
- **Endpoint averages can conceal extinction.** For example, the 150/20 setting ended with a mean of 131.4 sheep but only 0.1 wolves; the low wolf mean reflects many extinctions rather than a stable small predator population. Interpret endpoint means alongside survival proportions and trajectories.

The time-series plots show substantial early transients followed by configuration-specific outcomes. In the baseline, the animal populations settle into persistent but variable levels in many runs. In contrast, the poor-coexistence settings often show a population boom or collapse before the endpoint. Across the tested parameter values, the main result is not a monotonic resource effect but a sensitivity of persistence to the combination of starting grass and regeneration rate.

### Figures and data

The figures below summarize the factorial comparisons and across-run trajectories. Shaded bands/error bars represent the uncertainty shown by the analysis plots.

**Coexistence rates at the common endpoint**

![Both-species survival by initial grass and regrowth time](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/factorial_comparison/coexistence_by_grass_regrowth_time.png)

![Both-species survival by regrowth time within each initial-grass level](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/factorial_comparison/coexistence_survival_by_regrowth.png)

**Population trajectories and endpoint variation**

![Sheep trajectories across configurations](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/sheep_trajectories.png)

![Wolf trajectories across configurations](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/wolves_trajectories.png)

![Grass trajectories across configurations](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/grass_trajectories.png)

The endpoint boxplots are available as [sheep](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/sheep_final_comparison.png), [wolves](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/wolves_final_comparison.png), and [grass](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/grass_final_comparison.png). The full set of per-configuration figures and diagnostic plots is in [`simulation_output/EXP-01_resource_regeneration_coexistence/figures/`](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/).

Key machine-readable results:

- [Factorial cell summary](../../simulation_output/EXP-01_resource_regeneration_coexistence/analysis/factorial_cell_summary.csv): endpoint coexistence percentages and capped coexistence durations by cell.
- [Paired factorial effects](../../simulation_output/EXP-01_resource_regeneration_coexistence/analysis/factorial_effects.csv): simple contrasts between factor levels using shared seeds, with paired-bootstrap confidence intervals.
- [Configuration comparison summary](../../simulation_output/EXP-01_resource_regeneration_coexistence/figures/configuration_comparison/configuration_comparison_summary.csv): final population means, uncertainty, and survival rates.
- [Raw simulation output](../../simulation_output/EXP-01_resource_regeneration_coexistence/raw/simulation_results.csv): per-run, per-timestep measurements.
- [Experiment metadata](../../simulation_output/EXP-01_resource_regeneration_coexistence/metadata.json): model settings, run horizon, master seed, and generated run seeds.

## Limitations

- Each configuration has 30 stochastic runs. The confidence intervals are consequently wide for several cells; differences in point estimates should not automatically be treated as reliable effects.
- Conclusions apply to this 20 × 20 model, its default animal and energy parameters, the tested grass levels and regrowth times, and a 5,000-step horizon. They do not establish a general ecological optimum or persistence beyond that horizon.
- Endpoint survival is a binary measure. It does not distinguish a population that remained abundant from one that reached the endpoint with very few individuals. Reported final means include extinct runs as zero.
- The factorial contrasts use paired seeds and bootstrap intervals, but the simulation outputs are stochastic and comparisons are not evidence of a real-world causal relationship.

## Conclusion

Under the tested conditions, coexistence was most frequent at the baseline setting of 300 initial grass patches and 20-step regrowth: 20/30 runs, compared with at most 13/30 in any other tested configuration. Low initial grass consistently produced near-total wolf extinction. Fast regrowth did not ensure persistence, while the effect of slower regrowth changed with initial grass availability. This pattern is consistent with an interaction between resource starting level and regeneration timing, rather than a simple rule that increasing grass or accelerating regrowth improves coexistence. The baseline is the best-performing tested cell by endpoint coexistence rate, but the finite, stochastic sample means this should be described as the strongest result in this experiment, not as a definitive optimum.
