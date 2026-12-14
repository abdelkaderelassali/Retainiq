import { ChevronDown } from "lucide-react";
import { number, percent } from "../api";
import { Empty } from "./Interface";

export function PlanChart({ rows = [], label = "Risque moyen par offre" }) {
  return (
    <div className="chart-block">
      <div className="section-label">{label}</div>
      {rows.length ? (
        rows.map((row) => (
          <div className="bar-row" key={row.plan || row.region}>
            <span>{row.plan || row.region}</span>
            <div className="bar-track">
              <i style={{ width: `${row.mean_risk * 100}%` }} />
            </div>
            <strong>{percent(row.mean_risk)}</strong>
          </div>
        ))
      ) : (
        <Empty>Aucune donnée disponible.</Empty>
      )}
    </div>
  );
}
export function Distribution({ rows = [], threshold }) {
  const counts = Array.from(
    { length: 10 },
    (_, i) => rows.find((row) => row.bucket === i)?.customers || 0,
  );
  const maximum = Math.max(...counts, 1);
  return (
    <div className="chart-block">
      <div className="section-label">Distribution du risque</div>
      <div
        className="histogram"
        role="img"
        aria-label="Distribution du risque de résiliation"
      >
        {Number.isFinite(threshold) && (
          <div
            className="hist-threshold"
            data-threshold={threshold}
            style={{ left: `${threshold * 100}%` }}
          >
            <span>Seuil {percent(threshold)}</span>
          </div>
        )}
        {counts.map((count, i) => (
          <div className="hist-column" key={i}>
            <div className="hist-value">{count || ""}</div>
            <div
              className="hist-bar"
              style={{
                height: `${count ? Math.max((count / maximum) * 160, 1) : 0}px`,
                opacity: 0.35 + i * 0.065,
              }}
              title={`${i * 10}–${(i + 1) * 10} % : ${count} clients`}
            />
          </div>
        ))}
      </div>
      <div className="axis-labels">
        <span>0 %</span>
        <span>Probabilité de résiliation</span>
        <span>100 %</span>
      </div>
    </div>
  );
}
export function HistoryChart({ rows = [] }) {
  const mature = rows.filter((row) => row.churn_rate !== null);
  if (!mature.length)
    return <Empty>Aucune cohorte historique disponible.</Empty>;
  const maximum = Math.max(...mature.map((row) => row.churn_rate), 0.01) * 1.2;
  const points = mature
    .map(
      (row, i) =>
        `${40 + (i / Math.max(mature.length - 1, 1)) * 920},${210 - (row.churn_rate / maximum) * 175}`,
    )
    .join(" ");
  return (
    <div className="history-chart">
      <div className="section-label">Taux de résiliation observé</div>
      <svg
        viewBox="0 0 1000 250"
        role="img"
        aria-label="Évolution du taux de résiliation historique"
      >
        {[0, 0.5, 1].map((value) => (
          <g key={value}>
            <line
              x1="40"
              x2="960"
              y1={210 - value * 175}
              y2={210 - value * 175}
              stroke="#26222d"
              strokeDasharray="4 5"
            />
            <text x="0" y={214 - value * 175} fill="#857b91" fontSize="12">
              {percent(value * maximum)}
            </text>
          </g>
        ))}
        <defs>
          <linearGradient id="history-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#b5a0f1" stopOpacity=".22" />
            <stop offset="100%" stopColor="#b5a0f1" stopOpacity="0" />
          </linearGradient>
        </defs>
        <polygon
          points={`40,210 ${points} 960,210`}
          fill="url(#history-fill)"
        />
        <polyline
          points={points}
          fill="none"
          stroke="#b5a0f1"
          strokeWidth="2"
        />
        <text x="40" y="244" fill="#857b91" fontSize="12">
          {mature[0].observation_date}
        </text>
        <text x="960" y="244" textAnchor="end" fill="#857b91" fontSize="12">
          {mature.at(-1).observation_date}
        </text>
      </svg>
      <p className="fine-print">
        Cohortes historiques avec un résultat connu. Données synthétiques.
      </p>
    </div>
  );
}
export function ModelEvidence({ model }) {
  if (!model) return <Empty>Le modèle n’a pas encore été publié.</Empty>;
  return (
    <>
      <div className="model-heading">
        <div>
          <span className="section-label">Modèle publié</span>
          <h3>
            {{
              logistic_regression: "Régression logistique",
              random_forest: "Forêt aléatoire",
              gradient_boosted_trees: "Gradient Boosted Trees",
            }[model.name] || model.name}
          </h3>
        </div>
        <span className="tag">Seuil {percent(model.threshold)}</span>
      </div>
      <div className="metrics two-metrics">
        {[
          ["ROC AUC", model.test.roc_auc.toFixed(3)],
          ["PR AUC", model.test.pr_auc.toFixed(3)],
        ].map(([label, value]) => (
          <div className="metric" key={label}>
            <span>{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      <p className="fine-print">
        Évaluation sur {number(model.counts.test)} observations synthétiques de
        test.
      </p>
      <details className="model-details">
        <summary>
          Évaluation détaillée
          <ChevronDown size={15} />
        </summary>
        <div className="detail-grid">
          {[
            ["Précision", percent(model.test.precision)],
            ["Rappel", percent(model.test.recall)],
            ["F1", model.test.f1.toFixed(3)],
            ["Score de Brier", model.test.brier.toFixed(4)],
            ["Référence Brier", model.baseline_brier.toFixed(4)],
            ["Vrais positifs", model.test.tp],
            ["Faux positifs", model.test.fp],
            ["Faux négatifs", model.test.fn],
          ].map(([label, value]) => (
            <span key={label}>
              {label}
              <b>{value}</b>
            </span>
          ))}
        </div>
        <p className="fine-print">
          Séparation chronologique avec un embargo de 30 jours. Les résultats
          sur données synthétiques ne prouvent pas la performance sur de vrais
          abonnés.
        </p>
      </details>
    </>
  );
}
