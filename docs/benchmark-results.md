# Measured scale benchmark

Observed on 12 December 2026. One run per size, separate fresh containers and unique isolated lake paths. The application serving tables were not replaced by benchmark data.

Environment: Docker 29.7.2; engine limit 7.67 GiB, 12 visible logical CPUs. Spark 3.5.3 uses `local[2]` and a 2 GiB Java heap. These are local-mode measurements, not a multi-machine distributed-cluster benchmark.

## Scope

Included: Spark generation of realistic subscription feature ranges into raw JSON Delta Bronze; the production Silver parser, conflict detection, deduplication, all Great Expectations gates; Gold feature/cube writes; calibrated published MLlib model inference and Delta score writes; final scored-row verification.

Excluded: Kafka/CDC throughput, relational serving publication, SHAP request throughput and retraining on 1M/10M labels. The fixed model was fitted to the mature 12,000-row synthetic historical dataset. Background infrastructure and occasional API/browser verification were running on the same machine. No hardware-isolated throughput claim is made.

| Measurement | 1,000,000 rows | 10,000,000 rows |
|---|---:|---:|
| Spark startup (s) | 6.393 | 6.306 |
| Generate/write Bronze (s) | 16.650 | 53.314 |
| Production Silver + GX (s) | 75.322 | 394.262 |
| Gold features/cube (s) | 5.998 | 24.091 |
| Calibrated inference/write (s) | 12.545 | 20.066 |
| Verify score count (s) | 0.938 | 0.778 |
| Total elapsed (s) | 118.768 | 499.928 |
| Sampled peak container memory (GiB) | 3.233 | 4.318 |
| Sampled summed process RSS (GiB) | 3.278 | 2.865 |
| Stored Delta/data footprint (MiB) | 97.55 | 989.18 |
| Verified scored rows | 1,000,000 | 10,000,000 |

## Interpretation and limits

Ten times as many rows took 4.21 times the observed elapsed time. Silver/quality is the largest stage. Fixed startup/validation overhead, caching, spill and file layout affect this ratio; two single observations are not a scalability law.

Memory was sampled every 250 ms. Container cgroup memory includes filesystem cache. Summed Python/JVM/worker RSS can double-count shared pages, so the two columns are different measurements and must not be added together. Brief peaks between samples may be missed.

All generated records passed the production quality gate; invalid-record rejection is tested separately. No per-record explanations or 10M-row relational table were generated. The raw benchmark datasets remain in the Docker lake volume at the paths in the JSON artifacts.

Model version: `521610d6ae384b33bf3cde3f28cd126f`; logistic_regression, isotonic calibration. Both sizes used this same model.

## Reproduce

Pause scheduled processing and continuous ingestion, wait for active tasks to finish, then run each size in a fresh tools container. Restore processing afterward. Use sufficient free disk; these commands create isolated benchmark Delta tables.

```powershell
docker compose run --rm --no-deps -v "${PWD}/app:/app/app:ro" runner python3 -m app.benchmark --rows 1000000
docker compose run --rm --no-deps -v "${PWD}/app:/app/app:ro" runner python3 -m app.benchmark --rows 10000000
```
