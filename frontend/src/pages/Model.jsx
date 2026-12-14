import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { ModelEvidence } from "../components/Charts";
import Calibration from "../components/Calibration";
import {
  Empty,
  Loading,
  Notice,
  PageHeading,
  Tabs,
} from "../components/Interface";
import { number, percent, request } from "../api";

const NAMES = {
  logistic_regression: "Régression logistique",
  random_forest: "Forêt aléatoire",
  gradient_boosted_trees: "GBT",
};
export default function Model({ overview }) {
  const model = overview?.model;
  const [tab, setTab] = useState("evaluation"),
    [drift, setDrift] = useState(null),
    [error, setError] = useState("");
  useEffect(() => {
    if (tab === "drift")
      request("/drift")
        .then(setDrift)
        .catch((error) => setError(error.message));
  }, [tab]);
  return (
    <main className="workspace">
      <PageHeading
        section="Machine learning"
        title="Évaluation du modèle"
        description="Comparaison des candidats, fiabilité des probabilités et surveillance des distributions."
      />
      <Tabs
        items={[
          ["evaluation", "Évaluation"],
          ["calibration", "Calibration"],
          ["drift", "Dérive des données"],
        ]}
        value={tab}
        onChange={setTab}
        label="Diagnostics du modèle"
      />
      <Notice error={error} />
      {tab === "calibration" ? (
        <section className="surface spacious">
          <Calibration model={model} />
        </section>
      ) : tab === "drift" ? (
        !drift ? (
          <Loading />
        ) : drift.status !== "ok" ? (
          <Empty>
            La référence de dérive sera disponible après l’entraînement et le
            scoring.
          </Empty>
        ) : (
          <section className="surface spacious">
            <div className="block-heading">
              <div>
                <h2>Population Stability Index</h2>
                <p>
                  {number(drift.sample_count)} observations comparées à la
                  référence d’entraînement.
                </p>
              </div>
              <a
                className="small-link"
                href="http://localhost:3000"
                target="_blank"
                rel="noreferrer"
              >
                Grafana
                <ExternalLink size={14} />
              </a>
            </div>
            <div className="drift-policy">
              <strong>
                {drift.retrain_recommended
                  ? "Réentraînement demandé à Airflow"
                  : drift.drift_detected
                    ? "Dérive détectée - réentraînement sous conditions"
                    : "Pas de dérive au seuil d’intervention"}
              </strong>
              <p>
                Seuil PSI : {drift.threshold}. Déclenchement avec au moins 200
                observations, nouveaux labels matures et délai de six heures.
                Une dérive seule ne prouve pas une baisse de performance.
              </p>
              <p>
                Nouveaux labels matures :{" "}
                {drift.new_mature_labels ? "oui" : "non"} · Délai écoulé :{" "}
                {drift.cooldown_elapsed ? "oui" : "non"}
              </p>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Variable</th>
                    <th>PSI</th>
                    <th>Référence</th>
                    <th>Population courante</th>
                    <th>État</th>
                  </tr>
                </thead>
                <tbody>
                  {drift.metrics.map((metric) => (
                    <tr key={metric.feature}>
                      <td>
                        {metric.feature === "score"
                          ? "Score publié"
                          : metric.feature}
                      </td>
                      <td>{metric.psi.toFixed(4)}</td>
                      <td>{number(metric.reference_count)}</td>
                      <td>{number(metric.current_count)}</td>
                      <td>
                        <span
                          className={`risk-pill ${metric.psi >= drift.threshold ? "high" : ""}`}
                        >
                          {metric.psi >= drift.threshold
                            ? "À examiner"
                            : "Sous le seuil"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )
      ) : (
        <>
          <div className="model-layout">
            <section className="surface spacious">
              <ModelEvidence model={model} />
              {model?.test.precision_at_10pct !== undefined && (
                <div className="topk-metrics">
                  <div>
                    <span>Précision · top 10 %</span>
                    <strong>{percent(model.test.precision_at_10pct)}</strong>
                  </div>
                  <div>
                    <span>Lift · top 10 %</span>
                    <strong>{model.test.lift_at_10pct.toFixed(2)}×</strong>
                  </div>
                  <p>
                    Les {number(model.test.top_k_count)} observations de test
                    aux plus fortes probabilités ; référence de prévalence{" "}
                    {percent(model.test_prevalence)}. Les égalités sont
                    départagées par identifiant.
                  </p>
                </div>
              )}
            </section>
            <aside className="surface training-card">
              <span className="section-label">Protocole d’évaluation</span>
              <h2>Validation temporelle</h2>
              <p>
                Embargo de 30 jours. L’ajustement isotonique et son choix
                utilisent des sous-ensembles de validation disjoints ; le test
                reste réservé à l’évaluation finale.
              </p>
              {model && (
                <>
                  <dl>
                    <div>
                      <dt>Entraînement</dt>
                      <dd>{number(model.counts.train)} observations</dd>
                    </div>
                    <div>
                      <dt>Validation</dt>
                      <dd>{number(model.counts.validation)} observations</dd>
                    </div>
                    <div>
                      <dt>Test</dt>
                      <dd>{number(model.counts.test)} observations</dd>
                    </div>
                  </dl>
                  <div className="model-version">
                    <span>Version publiée</span>
                    <code>{model.version.slice(0, 12)}</code>
                  </div>
                </>
              )}
            </aside>
          </div>
          {model?.candidates && (
            <section className="surface candidate-comparison">
              <div className="block-heading">
                <div>
                  <h2>Comparaison des trois candidats</h2>
                  <p>
                    Mesures sur la moitié de validation réservée à la sélection,
                    après le choix de calibration.
                  </p>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Modèle</th>
                      <th>PR AUC</th>
                      <th>Brier</th>
                      <th>Précision top 10 %</th>
                      <th>Lift top 10 %</th>
                      <th>Calibration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {model.candidates.map((candidate) => (
                      <tr key={candidate.name}>
                        <td>
                          {NAMES[candidate.name]}
                          {candidate.name === model.name && (
                            <span className="winner-label">Publié</span>
                          )}
                        </td>
                        <td>{candidate.validation.pr_auc.toFixed(3)}</td>
                        <td>{candidate.validation.brier.toFixed(4)}</td>
                        <td>
                          {percent(candidate.validation.precision_at_10pct)}
                        </td>
                        <td>
                          {candidate.validation.lift_at_10pct.toFixed(2)}×
                        </td>
                        <td>
                          {{isotonic:"Isotonique",sigmoid:"Sigmoïde (Platt)",identity:"Identité"}[candidate.calibration.method]}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fine-print">
                Sélection du modèle par PR AUC de validation. La calibration
                n’est appliquée que si son Brier s’améliore d’au moins 1 % sur
                la validation indépendante.
              </p>
            </section>
          )}
        </>
      )}
    </main>
  );
}
