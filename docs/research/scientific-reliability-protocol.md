# Scientific reliability evaluation protocol (frozen before policy tuning)

Baseline commit: `8f2bbb55f308543da15cf5f313f0c68957312845`. The historical 20-batch diagnostic uses current seeds 1000–1019 and fixed reference seed 101; it is a reproduction check, **not** independent final evidence. All inputs are synthetic. The experimental unit is one independently seeded reference/current pair, not one alert or one overlapping slice.

## Partitions and generation

Use disjoint current seeds: stable development **2000–2099** (100 batches), validation **3000–3049** (50), held-out **4000–4099** (100). Pair each current seed with a separately seeded reference, using `reference_seed = 10000 + current_seed` and 5,000 reference records. Alternate current sizes 1,000, 2,000 and 5,000 by seed modulo 3. Keep the baseline generator's scoring rule and conditional outcome process fixed; vary only the documented seed and size unless the scenario mechanism explicitly calls for a change. No held-out result may influence policy selection.

For each partition, independently generate failure batches from the existing named scenario mechanisms (numerical drift, categorical drift, performance degradation, high-confidence errors, miscalibration, hidden slice failure, composition shift, partial/missing labels, insufficient slice support, label-coverage bias and quality failure). Use scenario-specific seeds disjoint from stable seeds and at least ten batches per mechanism in development, five in validation and ten in held-out where the mechanism supports seed variation. Record the actual executed count and any unimplemented requested strata; do not silently substitute detector output for ground truth. Add mild and moderate degradation mechanisms only after specifying their synthetic perturbation strength before evaluation. Keep the two original flagship seeds as regression gates, outside threshold selection.

## Candidate selection, frozen targets and reporting

Candidate search is bounded to: **C0**, the unchanged heuristic policy;
**C1**, require a newly widened reference-to-current slice gap for high
severity and require a slice's error share to exceed its population share by
at least 0.10 before emitting the existing 0.25-share warning; and **C2**,
add 95% Wilson interval non-overlap between independent reference/current
slice accuracy estimates before issuing a high slice accuracy-change alert.
The interval requirement applies to alert evidence, not to the descriptive
point estimates or exploratory ranking. C1 and C2 retain the original drift
and monitoring calculations and all raw slice metrics. Compare these
candidates on development and validation; do not add candidates after
examining held-out runs.

After C2 validation, an adaptive **C3** was added using only development and
validation evidence: require independent reference/current overall accuracy
Wilson interval non-overlap before escalating correlated classification metric
alerts to high severity, or an F1 drop exceeding its approximate independent
multinomial delta-method uncertainty with at least 10 observations per actual
class in both batches. Individual metric deterioration remains a warning when
that evidence is absent. C3 development stable actionable rate was 5/100 and
validation rate was 4/50; severe performance mechanisms remained actionable
in 10/10 and 5/5, and hidden-slice failures in 10/10 and 5/5. A denominator
correction made immediately before freezing uses a slice's share of *labeled*
records when judging error overconcentration; targeted validation of partial
labels and label-coverage bias did not change their statuses. This is an
explicit amendment before opening held-out seeds; the original C0–C2
candidate results remain recorded. **Frozen final policy: C3 with the labeled
share correction.** No policy change is permitted after held-out inspection.

Investigate, in order: (1) support and uncertainty of independent reference/current performance changes; (2) structural weak slices versus newly worsened slices; (3) sparse-bin MCE presentation; (4) related alert grouping while retaining raw findings. Candidate changes must retain Benjamini–Hochberg correction for the existing drift test families. Do not apply BH to F1, PSI, heuristic scores or overlapping slice metrics without valid p-values. Any F1 rule uses an **absolute** reference-minus-current drop with an inclusive boundary, supported labeled classes and defined F1 on both batches. No ratio to a near-zero reference F1 is permitted.

Choose a policy using development and validation only. Prefer the smallest policy change meeting, where jointly feasible, stable actionable rate ≤10%, stable critical rate ≤1%, severe-failure sensitivity ≥90%, preservation of both flagship diagnoses, and no unsupported-slice or missing-label degradation claims. Report the raw count even when grouping lowers user-facing issue count. If these objectives conflict, show the trade-off and freeze a documented choice before held-out evaluation. Do not retune after seeing held-out outcomes.

For baseline and final policy on the **same held-out pairs**, report stable warning/action-required/critical rates, raw and grouped count mean/median/90th percentile, per-mechanism and severity detection sensitivity, misses, insufficient-data rates, label behavior, and runtime. Use Wilson 95% intervals for each binomial rate and paired discordance counts for policy comparisons. The denominator is batches per mechanism; overlapping slice alerts are not independent trials. This experiment cannot establish production false-positive rates, causal explanations, or simultaneous family-wise error guarantees.

Execution must record Python/package versions, git commit, configuration JSON, seeds, reference and current row counts, machine-readable per-run results and summary plots. Generated CSVs need not be committed. The original [alert policy](../alert_policies.md) and [statistical methods](../statistical_methods.md) remain the source for existing formulas and limitations.
