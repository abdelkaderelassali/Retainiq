# KKBox real-data experiment

The live application still uses synthetic subscriptions. No KKBox performance result is claimed.

## Access attempt and label contract

The competition data page was inspected, but its file-list API returned HTTP 404 in this environment and no Kaggle API credentials are configured. Obtain the files through an authorized Kaggle account after accepting the applicable competition rules. Raw competition data must not be committed to this repository or redistributed with the demo.

The KKBox target is **non-renewal within 30 days after membership expiration**. It is not cancellation in the next 30 days after an arbitrary feature observation. The official labels and the expiry cohort must therefore remain distinct from the demo's `churn_30d` target. See the [competition data](https://www.kaggle.com/competitions/kkbox-churn-prediction-challenge/data), [competition rules](https://www.kaggle.com/c/kkbox-churn-prediction-challenge/rules) and [Databricks label-preparation example](https://www.databricks.com/notebooks/churn/1-data-preparation.html).

## Implemented preparation adapter

`app/kkbox.py` reads locally supplied transactions, members, activity logs and official labels, then writes a separate Delta cohort with a `cohort-contract.json` manifest. It:

- Uses only transactions and listening activity on or before an explicit feature cutoff.
- Keeps `target_churn_after_expiry`, expiry date and `label_available_date = expiry + 30 days`.
- Requires a verified label-availability date covering the complete expiry cohort.
- Uses a dataset-specific feature set: engagement, transactions, contract information and tenure. It does not invent missing support tickets or payment failures.
- Excludes divergent last-day transactions rather than guessing their intraday order; reports ambiguous and missing features.
- Leaves missing features visible for training-only imputation. It never replaces the active synthetic pipeline or mixes incompatible targets/features.

Example after obtaining the files (replace paths and verify cohort dates against the actual release):

```powershell
docker compose run --rm --no-deps -v "${PWD}/app:/app/app:ro" -v "${PWD}/data/external/kkbox:/kkbox:ro" runner python3 -m app.kkbox --transactions /kkbox/transactions.csv --members /kkbox/members.csv --logs /kkbox/user_logs.csv --labels /kkbox/train.csv --cutoff 2017-01-31 --cohort-month 2017-02 --labels-as-of 2017-04-01 --output /lake/kkbox/cohort-2017-02
```

An actual experiment still requires authorized files, source-coverage and cancellation/ordering audits, sufficient mature cohorts, a dataset-specific training profile and an evaluation timeline respecting label availability. A two-month train/test shortcut must not silently assume that all delayed February outcomes were known before March predictions. Synthetic model accuracy cannot be used as a real KKBox result.
