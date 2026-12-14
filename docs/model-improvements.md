# Model and monitoring improvements - measured run

Selected model: **logistic_regression**, run `97996d1004f242c1a23986d54a13a942`, version `a8829f4216bb432096c61c9a9825e98a`, trained on 12 December 2026 after the switch to the realistic generator (price list per plan, correlated behaviour, 9.1 % observed monthly churn on 12,000 historical customers). All results use synthetic data; no KKBox performance is claimed.

## Evaluation protocol

Chronological train/validation/test sizes: 3,600/1,280/2,480. A 30-day maturity embargo separates eligible windows (validation starts 29 July 2026, test 12 September 2026). Validation was partitioned by customer hash: 683 observations for fitting sigmoid and isotonic calibration and 597 for calibration decisions, threshold tuning and candidate selection. Calibration samples are capped at 50,000 per partition; the complete decision/test partitions are evaluated with Spark.

Raw, sigmoid (Platt on log-odds) and isotonic probabilities are compared by Brier on the disjoint decision partition. The best mapping is retained only if it improves raw Brier by at least 1%; sigmoid must have positive slope. No calibrator or threshold is selected on test outcomes. Candidate selection uses decision-partition PR AUC, not test results. The raw and deployed score diagnostics are evaluated only after choosing the winner.

| Candidate | Validation PR AUC | Validation ROC AUC | Validation Brier | Precision top 10% | Lift top 10% | Calibration | Threshold |
|---|---:|---:|---:|---:|---:|---|---:|
| logistic_regression | 0.4156 | 0.8152 | 0.07879 | 48.33% | 4.509 | sigmoid | 0.20 |
| random_forest | 0.3896 | 0.7879 | 0.08034 | 41.67% | 3.887 | identity | 0.20 |
| gradient_boosted_trees | 0.3606 | 0.7731 | 0.08320 | 36.67% | 3.420 | identity | 0.15 |

Portable/Spark prediction agreement: maximum error ≤ 1.5e-16 for all three candidates.

## Calibration comparison on independent validation

| Model | Raw Brier | Sigmoid Brier | Isotonic Brier | Selected |
|---|---:|---:|---:|---|
| logistic_regression | 0.07989 | 0.07879 | 0.07903 | sigmoid |
| random_forest | 0.08034 | 0.08018 | 0.08049 | identity (gain < 1 %) |
| gradient_boosted_trees | 0.08320 | 0.08251 | 0.08464 | identity (gain < 1 %) |

## Selected model held-out test

- Raw Brier: **0.06672**; deployed calibrated Brier: **0.06575**; constant-reference Brier: 0.08184.
- ROC AUC: 0.83887; PR AUC: 0.42292 against a prevalence reference of 0.08992; precision: 40.56%; recall: 45.29%; F1: 0.42797 at threshold 0.20.
- Confusion counts: TP 101, FP 148, FN 122, TN 2,109.
- Top 10%: 248 observations, precision **40.73%**, lift **4.529x** versus prevalence 8.99%.
- Expected calibration error (10 equal-width bins): 0.00821 deployed versus 0.02043 raw.

These scores are lower than the earlier run (ROC AUC 0.889 on the uniform generator) because the realistic generator has rarer churn, correlated features and more overlap between churners and stayers. They are the more honest figures to present.

Top-K is ranked by deployed probability, descending raw probability to break calibration ties, then snapshot_id for deterministic exact ties. Serving risk/value queues use raw probability as their secondary key too. It is not a measured ROI or a causal campaign metric. The operational retention queue instead multiplies probabilities by account fees and stated scenario assumptions. Isotonic calibration can output extremes and flat regions on small samples; the reliability plot exposes remaining uncertainty rather than guaranteeing calibration in every bin.

## Version-matched SHAP

The selected MLlib pipeline is exported to a portable predictor, checked against Spark to numerical tolerance on deterministic training examples for all three candidates. Per-client permutation SHAP explains the same calibrated probability, using 32 training background observations and eight forward/reverse permutation cycles. The API checks additivity and agreement with the published score. Contributions are probability points, with independent feature masking, not causes. Original account rules remain separate.

## Drift and retraining

Feature and score PSI use frozen training quantile bins, with 0.5 count smoothing for empty bins. Ten metric series are exposed in Prometheus/Grafana. The configurable default threshold is 0.2, with at least 200 live observations. A retraining request also requires new mature labels and a six-hour cooldown; otherwise drift remains visible without repeatedly retraining on unchanged outcomes. The Airflow gate checks this request as well as first/manual/daily training conditions.

Distribution drift does not prove performance drift. The 0.2 intervention level is an operational heuristic, not a statistical guarantee. The Prometheus alert requires 15 minutes of persistence; no external notifications are sent.

## Sources for methodology

- [Probability calibration](https://scikit-learn.org/stable/modules/calibration.html).
- [SHAP permutation explainer](https://shap.readthedocs.io/en/latest/generated/shap.PermutationExplainer.html).
- [Spark MLlib classification](https://spark.apache.org/docs/3.5.3/ml-classification-regression.html).
