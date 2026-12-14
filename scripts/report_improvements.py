"""Write measured results from saved run artifacts; never supplies placeholder metrics."""
import json
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parents[1]
results=[json.loads((root/f'artifacts/benchmark-{size}.json').read_text()) for size in ['1m','10m']]
assert all(item['status']=='passed' and item['rows']==item['scored_rows'] for item in results)
model_path = root/'artifacts/model-evaluation-calibration-fix.json'
model=json.loads((model_path if model_path.exists() else root/'artifacts/model-evaluation-upgraded.json').read_text())
hardware=json.loads(subprocess.check_output(['docker','info','--format','{{json .}}'],text=True))
gib=lambda value:value/(1024**3)
lines=['# Measured scale benchmark','',
       'Observed on 12 December 2026. One run per size, separate fresh containers and unique isolated lake paths. The application serving tables were not replaced by benchmark data.','',
       f"Environment: Docker {hardware['ServerVersion']}; engine limit {gib(hardware['MemTotal']):.2f} GiB, {hardware['NCPU']} visible logical CPUs. Spark {results[0]['spark_version']} uses `local[2]` and a 2 GiB Java heap. These are local-mode measurements, not a multi-machine distributed-cluster benchmark.",'',
       '## Scope','',
       'Included: Spark generation of realistic subscription feature ranges into raw JSON Delta Bronze; the production Silver parser, conflict detection, deduplication, all Great Expectations gates; Gold feature/cube writes; calibrated published MLlib model inference and Delta score writes; final scored-row verification.','',
       'Excluded: Kafka/CDC throughput, relational serving publication, SHAP request throughput and retraining on 1M/10M labels. The fixed model was fitted to the mature 12,000-row synthetic historical dataset. Background infrastructure and occasional API/browser verification were running on the same machine. No hardware-isolated throughput claim is made.','',
       '| Measurement | 1,000,000 rows | 10,000,000 rows |','|---|---:|---:|']
stages=[('Spark startup','spark_startup'),('Generate/write Bronze','bronze_generate_write'),('Production Silver + GX','silver_production_quality_gx'),('Gold features/cube','gold_features_cube'),('Calibrated inference/write','deployed_model_score_write'),('Verify score count','verify_scored_count')]
for label,key in stages:lines.append(f"| {label} (s) | {results[0]['stages'][key]:.3f} | {results[1]['stages'][key]:.3f} |")
for label,key,convert in [('Total elapsed (s)','total_seconds',lambda value:f'{value:.3f}'),('Sampled peak container memory (GiB)','container_memory_bytes',lambda value:f'{gib(value):.3f}'),('Sampled summed process RSS (GiB)','process_rss_bytes',lambda value:f'{gib(value):.3f}'),('Stored Delta/data footprint (MiB)','stored_bytes',lambda value:f'{value/(1024**2):.2f}'),('Verified scored rows','scored_rows',lambda value:f'{value:,}')]:
    lines.append(f"| {label} | {convert(results[0][key])} | {convert(results[1][key])} |")
lines += ['', '## Interpretation and limits','',
          f"Ten times as many rows took {results[1]['total_seconds']/results[0]['total_seconds']:.2f} times the observed elapsed time. Silver/quality is the largest stage. Fixed startup/validation overhead, caching, spill and file layout affect this ratio; two single observations are not a scalability law.",'',
          'Memory was sampled every 250 ms. Container cgroup memory includes filesystem cache. Summed Python/JVM/worker RSS can double-count shared pages, so the two columns are different measurements and must not be added together. Brief peaks between samples may be missed.','',
          'All generated records passed the production quality gate; invalid-record rejection is tested separately. No per-record explanations or 10M-row relational table were generated. The raw benchmark datasets remain in the Docker lake volume at the paths in the JSON artifacts.','',
          f"Model version: `{results[0]['model_version']}`; {results[0]['model']}, {results[0]['calibration']} calibration. Both sizes used this same model.",'',
          '## Reproduce','', 'Pause scheduled processing and continuous ingestion, wait for active tasks to finish, then run each size in a fresh tools container. Restore processing afterward. Use sufficient free disk; these commands create isolated benchmark Delta tables.','',
          '```powershell', 'docker compose run --rm --no-deps -v "${PWD}/app:/app/app:ro" runner python3 -m app.benchmark --rows 1000000',
          'docker compose run --rm --no-deps -v "${PWD}/app:/app/app:ro" runner python3 -m app.benchmark --rows 10000000','```','']
(root/'docs/benchmark-results.md').write_text('\n'.join(lines),encoding='utf-8')
text=['# Model and monitoring improvements - measured run','',
      f"Selected model: **{model['name']}**, run `{model['run_id']}`, version `{model['version']}`. All results below use synthetic data; no KKBox performance is claimed.",'',
      '## Evaluation protocol','',
      f"Chronological train/validation/test sizes: {model['counts']['train']:,}/{model['counts']['validation']:,}/{model['counts']['test']:,}. A 30-day maturity embargo separates eligible windows. Validation was partitioned by customer hash: {model['validation_calibration_fit_count']} observations for fitting sigmoid and isotonic calibration and {model['validation_selection_count']} for calibration decisions, threshold tuning and candidate selection. Calibration samples are capped at 50,000 per partition; the complete decision/test partitions are evaluated with Spark.",'',
      'Raw, sigmoid (Platt on log-odds) and isotonic probabilities are compared by Brier on the disjoint decision partition. The best mapping is retained only if it improves raw Brier by at least 1%; sigmoid must have positive slope. No calibrator or threshold is selected on test outcomes. Candidate selection uses decision-partition PR AUC, not test results. The raw and deployed score diagnostics are evaluated only after choosing the winner.','',
      '| Candidate | Validation PR AUC | Validation Brier | Precision top 10% | Lift top 10% | Calibration | Portable/Spark maximum error |',
      '|---|---:|---:|---:|---:|---|---:|']
for candidate in model['candidates']:
    m=candidate['validation']
    text.append(f"| {candidate['name']} | {m['pr_auc']:.4f} | {m['brier']:.5f} | {m['precision_at_10pct']:.2%} | {m['lift_at_10pct']:.3f} | {candidate['calibration']['method']} | {candidate['portable_parity_max_error']:.2e} |")
text += ['', '## Calibration comparison on independent validation', '', '| Model | Raw Brier | Sigmoid Brier | Isotonic Brier | Selected |', '|---|---:|---:|---:|---|']
for candidate in model['candidates']:
    c=candidate['calibration']
    text.append(f"| {candidate['name']} | {c.get('raw_validation_brier',float('nan')):.5f} | {c.get('sigmoid_validation_brier',float('nan')):.5f} | {c.get('isotonic_validation_brier',float('nan')):.5f} | {c['method']} |")
m=model['test']
text += ['', '## Selected model held-out test','',
         f"- Raw Brier: **{model['test_raw']['brier']:.5f}**; deployed calibrated Brier: **{m['brier']:.5f}**; constant-reference Brier: {model['baseline_brier']:.5f}.",
         f"- ROC AUC: {m['roc_auc']:.5f}; PR AUC: {m['pr_auc']:.5f}; precision: {m['precision']:.2%}; recall: {m['recall']:.2%}; F1: {m['f1']:.5f}.",
         f"- Top 10%: {m['top_k_count']} observations, precision **{m['precision_at_10pct']:.2%}**, lift **{m['lift_at_10pct']:.3f}x** versus prevalence {model['test_prevalence']:.2%}.",
         f"- Expected calibration error (10 equal-width bins): {m['ece']:.5f}. Reliability curves include nonempty-bin counts and the ideal diagonal.",
         '', 'Top-K is ranked by deployed probability, descending raw probability to break calibration ties, then snapshot_id for deterministic exact ties. Serving risk/value queues use raw probability as their secondary key too. It is not a measured ROI or a causal campaign metric. The operational retention queue instead multiplies probabilities by account fees and stated scenario assumptions. Isotonic calibration can output extremes and flat regions on small samples; the reliability plot exposes remaining uncertainty rather than guaranteeing calibration in every bin.','',
         '## Version-matched SHAP','',
         'The selected MLlib pipeline is exported to a portable predictor, checked against Spark to numerical tolerance on deterministic training examples for all three candidates. Per-client permutation SHAP explains the same calibrated probability, using 32 training background observations and eight forward/reverse permutation cycles. The API checks additivity and agreement with the published score. Contributions are probability points, with independent feature masking, not causes. Original account rules remain separate.','',
         '## Drift and retraining','',
         'Feature and score PSI use frozen training quantile bins, with 0.5 count smoothing for empty bins. Ten metric series are exposed in Prometheus/Grafana. The configurable default threshold is 0.2, with at least 200 live observations. A retraining request also requires new mature labels and a six-hour cooldown; otherwise drift remains visible without repeatedly retraining on unchanged outcomes. The Airflow gate checks this request as well as first/manual/daily training conditions.','',
         'Distribution drift does not prove performance drift. The 0.2 intervention level is an operational heuristic, not a statistical guarantee. The Prometheus alert requires 15 minutes of persistence; no external notifications are sent.','',
         '## Sources for methodology','',
         '- [Probability calibration](https://scikit-learn.org/stable/modules/calibration.html).',
         '- [SHAP permutation explainer](https://shap.readthedocs.io/en/latest/generated/shap.PermutationExplainer.html).',
         '- [Spark MLlib classification](https://spark.apache.org/docs/3.5.3/ml-classification-regression.html).','']
(root/'docs/model-improvements.md').write_text('\n'.join(text),encoding='utf-8')
print('Wrote docs/benchmark-results.md and docs/model-improvements.md')
for item in results:print(item['rows'],item['total_seconds'],f"{gib(item['container_memory_bytes']):.3f} GiB container peak")
