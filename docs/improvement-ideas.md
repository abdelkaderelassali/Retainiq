# Improvements that strengthen the project

## Recommended project: churn risk + retention decisions

Keep the original churn topic. Its strongest extension is connecting predictions to decisions and showing a working live data pipeline. RetainIQ already includes a 30-day risk score, observable action signals, plan/region analytics, a capacity-limited contact queue, explicit scenario economics, and operational monitoring.

## Next improvements, in priority order

| Improvement | Value | Data/evidence needed | Current status |
|---|---|---|---|
| Validate on real subscription history | Establishes whether the model generalizes beyond synthetic rules | Authorized, anonymized or properly governed observations and mature cancellation outcomes | Future |
| Separate payment-related and voluntary churn | Supports different operational responses | Explicit cancellation reason and failed-payment resolution outcomes | Future; current target combines cancellation outcomes |
| Probability calibration and drift checks | Makes risk estimates and value calculations more trustworthy over time | Later labeled cohorts, calibration curves, PSI or distribution comparisons | Future |
| Measure retention campaigns | Establishes whether an action actually improves outcomes | Randomized control/treatment assignment, contact costs and observed renewals | Future |
| Treatment-specific uplift modeling | Prioritizes customers whose outcome changes because of an intervention | Sufficient randomized or defensibly identified campaign evidence | Later; do not infer from ordinary churn scores |
| Incremental Silver/Gold and scale benchmark | Demonstrates why the Big Data stack is needed at meaningful volume | Million-row dataset, stage timings, throughput and memory measurements | Future benchmark; current code uses full downstream rebuilds |
| Model promotion checks and rollback | Prevents replacing a model with an unacceptable candidate | Declared acceptance policy, validation gates, version history, rollback rehearsal | Future; demo automatically selects validation winner |

Avoid adding unrelated fraud detection or recommendation systems before the required pipeline is demonstrable. A focused, well-evaluated retention platform gives a clearer business story and a more defensible presentation.

