# Decision Center — implemented and measured

RetainIQ now answers: **With this budget and contact capacity, which clients should receive which action, and how should we test the plan?** The page is `/decisions`, accessible from the sidebar and homepage. Plan, experiment results, uplift evidence and event tasks are separate tabs.

## What the user can do

1. Set budget, contact capacity, margin and value horizon. The default example uses 5,000 monetary units and 100 maximum contacts.
2. Build a plan with at most one action per client: billing assistance, support call, discount, or no action. Inspect per-client cost, incremental retention estimate and expected net value. Individual customer drawers also compare all four options.
3. Compare the selected plan with risk-only ordering and 100 seeded random orderings under the same budget, capacity, action model and costs.
4. Run an explicitly simulated campaign. Immutable 80/20 contact/control assignments and generated day-30 outcomes are saved, with treatment/control retention rates and an uncertainty interval.
5. Review explicit payment-failure events as Kafka-created team tasks, then mark tasks handled. No customer messages, discounts or payments are executed.

All treatment effects, trial data, experiment results and economics are synthetic assumptions. None of these numbers establishes real-world causal benefit or revenue. The earlier manual pilot is separate; its outcomes are not used to fit this model.

## Uplift experiment and model

Version `f34af59e73014b1a8f248cbc98040b39`; MLflow run `5facbce235e04d868915df169a9833b4` in experiment `retention-uplift-synthetic`.

The reproducible trial contains 60,000 generated profiles, randomized independently into four equally likely arms (propensity 0.25). One factual binary retention outcome per customer is sampled from the declared action-effect mechanism. 48,000 records train four histogram gradient-boosting classifiers (a multi-arm T-learner); 12,000 separate records evaluate them. Hyperparameters are fixed in code, not chosen on test results.

For each action, the estimator subtracts predicted no-action retention from predicted action retention. The original calibrated Spark churn model remains separate and supplies risk-only ordering. Uplift prediction does not multiply churn risk by an assumed universal success rate.

The synthetic mechanism assumes that billing help works better after payment failures; support works better with support tickets/usage decline; discounts work better for expensive short contracts. Irrelevant contact can harm retention. These are declared generator assumptions, not discoveries about real subscribers. Counterfactual probabilities generate the synthetic factual labels and enable an oracle diagnostic on test; they are never estimator features or direct training targets. Campaign simulation uses the same declared mechanism to sample new outcomes, rather than manufacturing success from the model's own predictions.

| Trial arm | Training records | Factual test records | Factual test Brier |
|---|---:|---:|---:|
| none | 11,944 | 2,960 | 0.08693 |
| billing | 11,901 | 3,019 | 0.08076 |
| support | 12,051 | 2,957 | 0.03249 |
| discount | 12,104 | 3,064 | 0.08745 |

Oracle uplift RMSE on independent synthetic test profiles: **0.07717**. Under the known mechanism, the learned unconstrained policy has mean net value **14.70 u./client**, versus **15.82** for the oracle. This diagnostic assumes 70% margin and six retained months. It is not a realized campaign result or a budget-constrained benchmark. Per-client treatment-effect uncertainty is not estimated; small differences may be noise.

Artifacts include the four fitted models, evaluation metadata and `randomized-trial.npz` containing only pre-action features, assigned arm and factual labels. They are versioned in the lake and logged in MLflow. The uplift estimator is local scikit-learn; the existing churn comparison still uses Spark MLlib.

## Budget optimization and fair comparisons

Expected incremental net value = estimated retention uplift at 30 days × monthly fee × margin × retained-month scenario − reserved action cost.

Costs are 8 u. for billing assistance, 18 u. for support, and 5 u. plus 20% of monthly fee for three months for discount. The full discount is reserved unconditionally; it is not reduced by predicted renewal probability. Applying a 30-day uplift to a six-month value is an explicit scenario assumption, not a fitted survival/revenue model.

A multiple-choice integer program uses integer cents, one action maximum per customer, a budget constraint and a contact-capacity constraint. Nonpositive-value actions are omitted; no action is implicit and free. Solver time is capped at six seconds with 0.1% relative tolerance. A feasible greedy fallback is available; a limited solve is not labelled globally optimal. Feasibility is checked before publication. Limits are maxima: the plan need not spend every unit or fill every contact slot.

Risk-only and random policies use the same eligible population and estimated action values, choosing the best positive affordable action in their ordering. Random targeting reports the mean and 10–90% range over 100 fixed-seed orderings. That range describes random ordering variation, not uplift uncertainty. Baseline expected values share the learned model, so agreement with them is not independent evidence of treatment effectiveness.

Observed saved plan `d94d7612-190e-4feb-932f-0253120f5212` uses 4,094 eligible clients and a frozen portfolio with hash `cdfca1894c785f193022c47ec8c16f9c37edc461c08235126c9dc5bb2febc882`. Source features, model versions, all four predictions and assumptions are stored with the plan independently of later serving refreshes.

| Strategy | Contacts | Reserved cost (u.) | Estimated incremental net value (u.) |
|---|---:|---:|---:|
| Decision plan | 100 | 1500.00 | 17380.46 |
| Risk only | 100 | 1657.05 | 11845.27 |
| Random mean, 100 orderings | 100 | 1476.24 | 4708.12 |

The selected plan contains 70 support calls and 30 billing actions. The top 200 individual recommendations also contain discounts; 2,684 eligible clients have no action as their best estimated option. These counts are frozen example evidence, not a promise for a changing live portfolio.

## Campaign execution and measurement

Saved simulated run `75ac8983-eda0-412f-816a-49f3b3ca6f05` retained 69 of 79 treatment clients and 8 of 21 controls. Observed difference: 49.25 percentage points; conservative Wilson-arm difference interval: 19.12 to 72.23 pp. This interval is formed by subtracting Wilson arm bounds, not a fitted uplift confidence band. Results are generated immediately for simulated day 30, without backdating an actual follow-up period.

Only treatment clients incur action cost: 1202.00 u. in this saved run. The planned comparison assumes contacting every selected client; the randomized execution withholds actions from its controls and therefore uses fewer contacts and less money. The run does not report realized ROI from synthetic renewal counts.

Replaying the same plan returns the same saved run. Transactional advisory locks and enrollment checks prevent customers entering two decision experiments or overlapping the earlier manual pilot. All prior pilot assignments, including simulated controls, are excluded from new plans. An intervening experiment can make a preview ineligible; the API then asks the user to rebuild. Outcomes remain separate from churn/uplift training data. A real deployment needs action delivery instrumentation and genuinely mature randomized outcomes before fitting real effects.

## Seconds-scale payment tasks

A dedicated lightweight Kafka consumer follows explicit `event_type=payment_failed` source events. It shares the numeric feature contract with Silver, requires valid unlabeled nonfuture snapshots, loads the versioned portable calibrated churn predictor, and atomically stores an event score plus a billing-review task. It does not require another Spark JVM or wait for scheduled Gold publication. A payment task is an operational review, even when the predicted churn risk is low; it is not an automatic treatment decision.

Actual inserted PostgreSQL demo event produced task `f029d29b-da98-59af-8338-c9f5bc40dd43` in **0.674948 seconds** from the CDC source timestamp; insertion-to-observation was 1.057 seconds in the observed test. These are single local measurements, not a latency SLA. The web inbox polls every three seconds. The five-minute portfolio publication remains separate and can show an older score until its next cycle.

Offsets are committed per processed message after SQL commit. The unique `topic:partition:offset` key prevents duplicate tasks after replay. The consumer begins at latest offsets only for its first group assignment; retained committed offsets resume afterward. Tasks preserve event model version, source timestamp, features, score, status and completion time. Invalid snapshots cannot create scored tasks. No external notifications are configured. This local consumer has no separate health endpoint or paging policy yet.

## Verification and reproduction

`uplift-init` now prepares the model automatically on first Compose launch; the API waits for successful initialization. On the existing lake it retained the same model version and exited successfully. Nginx resolves the API through Docker DNS with a short cache, so an API container replacement does not leave a stale upstream address. Final proxy GET/query/POST checks and three targeted browser checks passed after service recreation.


- Twenty deployed Edge browser tests passed, including budgeted and zero-budget plans, baseline panels, four-action client recommendations, persisted experiment results, real Kafka task visibility, status controls, all earlier routes and mobile layouts. A mobile tab overflow found by the checks was fixed. Desktop/mobile screenshots were visually inspected.
- Four decision unit tests passed, including brute-force comparison on small multiple-choice budget problems and negative effects in the simulator; seven API tests and two project structure/syntax checks passed.
- Restricted-role decision integration passed for frozen inputs, budget/capacity, simulated control safety, idempotent runs and cross-experiment exclusion. Disposable fixtures were removed.
- Restricted-role event integration passed for calibrated scores, duplicate offsets, invalid/nonpayment filtering and idempotent task completion. The actual CDC/Kafka source-to-task demo also passed; its task remains open for the team to try.

```powershell
docker compose up -d --build
# uplift-init trains once automatically; this command deliberately retrains/versions it:
docker compose run --rm --no-deps -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 runner python3 -m app.uplift
# Wait until payment-alerts has joined its Kafka group, then inject a labelled demo event:
docker compose run --rm --no-deps runner python3 -m app.realtime demo
```

Open `http://localhost:8501/decisions`. Building plans and running simulated experiments is available in the UI. All features use synthetic local data. Survival analysis and multilingual complaint modeling are outside this iteration.

Method references: [SciPy integer optimization](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html), [histogram gradient boosting](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingClassifier.html), [Kafka consumer commit behavior](https://kafka-python.readthedocs.io/en/master/apidoc/KafkaConsumer.html).
