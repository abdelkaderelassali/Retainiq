# RetainIQ frontend

React + Vite interface inspired by the supplied dark French analytics reference. Includes guided analyses, a metadata catalog, local CSV previews, portfolio filters, charts, model evaluation and service status.

## Page structure

| URL | Purpose |
|---|---|
| `/` | Live portfolio overview with KPI cards, risk distribution, priority accounts and publication status |
| `/clients` | Server-side search, sorting, pagination, filters, CSV export and individual customer drawers |
| `/analyses` | Portfolio indicators and one chart at a time; historical trends in a separate tab |
| `/donnees` | Source connection and local files; catalog and schemas opened on demand |
| `/modele` | Three-model comparison, Top-K metrics, reliability curves, training protocol and PSI |
| `/decisions` | Budget, next best action, synthetic uplift, simulated experiment measurement and Kafka task inbox |
| `/campagnes` | Persistent randomized pilot assignments, contacts and outcomes |
| `/systeme` | Infrastructure health and pipeline publication |
| `/assistant` | Secondary guided question-and-answer tool |

A persistent application sidebar groups portfolio work and platform management. React Router renders a dedicated screen for each URL, with lazy-loaded page bundles, refresh and browser Back support. Mobile navigation uses a drawer. Page components live under `src/pages`; shared components live under `src/components`; the active stylesheet is `src/app.css`. The former landing-page styles were removed. HTML responses use no-store caching to serve the current build.

```powershell
npm ci
npm run dev
```

Development URL: http://localhost:5173. Vite proxies `/api` to localhost:8000. Start the Python API from the repository root with `docker compose up -d api`.

```powershell
npm run build
npx playwright test
```

Browser tests use installed Microsoft Edge against the deployed application at localhost:8501. Screenshot artifacts are stored in the root `artifacts` folder.

Deployment from the repository root:

```powershell
docker compose up -d --build --no-deps api dashboard
```

| API route | Purpose |
|---|---|
| GET /api/health | Database reachability and prediction count |
| GET /api/overview | Portfolio metrics, plan/region aggregates, histogram, options, model and last publication |
| GET /api/predictions | Customer observations filtered by plan, region, min_risk, positive_only and limit |
| GET /api/customers | Server-paginated customer list: search, filters, sort (risk/value/fee), page and page_size (20/50/100) |
| GET /api/history | Daily historical cohorts and observed churn |
| GET /api/catalog | Schemas, ownership, lineage and policy targets |
| GET /api/system | Real service health |
| GET /api/export.csv | Filtered customer export, capped at 50,000 rows |
| POST /api/analyze | JSON question routed to a supported fixed read-only analysis |

Supported questions cover customer risk, offers/regions, historical trends and model evaluation. Unsupported questions return guidance. There is no external AI call or arbitrary SQL generation. Uploaded CSVs are parsed locally and are not submitted to the API or used for inference/training.

Diagnostics endpoints: `GET /api/drift`, `GET /api/explanations?snapshot_id=...`, `GET /api/campaigns`, and `GET /api/campaigns/client?customer_id=...`. Client details load SHAP on request. Campaign POST routes enroll, record contact and record outcome; writes require local origins and use restricted SQL privileges. See `app/api.py` for exact request bodies. No customer communications are sent.

Calibration compares raw, sigmoid (Platt) and isotonic Brier on independent validation. The system page displays actual quarantined examples and reasons. Campaign examples show persistent simulated labels, a banner and an effectiveness-exclusion notice.

Decision API: `GET /api/decisions`, `GET /api/decisions/client?snapshot_id=...`, `POST /api/decisions/plan` (budget, capacity, months, margin), `POST /api/decisions/run` (plan_id). Event inbox: `GET /api/alerts`, `POST /api/alerts/complete` (task_id). Plans persist frozen inputs and model versions. Simulations use independent 80/20 assignment and do not send customer communications. The UI labels simulated effects/outcomes and shows budget constraints, costs and common-model baselines explicitly.
