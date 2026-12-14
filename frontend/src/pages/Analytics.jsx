import { useEffect, useState } from "react";
import { number, percent, request } from "../api";
import { Distribution, HistoryChart, PlanChart } from "../components/Charts";
import { Loading, Notice, PageHeading, Tabs } from "../components/Interface";

export default function Analytics({ overview }) {
  const [view, setView] = useState("portfolio");
  const [segment, setSegment] = useState("plans");
  const [history, setHistory] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (view === "history" && !history)
      request("/history")
        .then((data) => setHistory(data.rows))
        .catch((error) => setError(error.message));
  }, [view, history]);
  return (
    <main className="workspace">
      <PageHeading
        section="Analyses"
        title="Analyses du churn"
        description="Comparez les segments de clientèle et suivez les cohortes historiques."
      />
      <Tabs
        label="Analyses disponibles"
        value={view}
        onChange={setView}
        items={[
          ["portfolio", "Portefeuille"],
          ["history", "Historique"],
        ]}
      />
      <Notice error={error} />
      {view === "portfolio" ? (
        !overview ? (
          <Loading />
        ) : (
          <>
            <div className="metrics three-metrics">
              {[
                ["Clients analysés", number(overview.summary.customers)],
                ["À haut risque", number(overview.summary.high_risk)],
                ["Risque moyen", percent(overview.summary.mean_risk)],
              ].map(([label, value]) => (
                <div className="metric" key={label}>
                  <span>{label}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            <section className="surface single-chart">
              <div className="chart-heading">
                <div>
                  <h2>Répartition du risque</h2>
                  <p>Probabilité de résiliation dans les 30 prochains jours.</p>
                </div>
                <select
                  aria-label="Comparer le risque"
                  value={segment}
                  onChange={(event) => setSegment(event.target.value)}
                >
                  <option value="plans">Par offre</option>
                  <option value="regions">Par région</option>
                  <option value="distribution">Par niveau de risque</option>
                </select>
              </div>
              {segment === "distribution" ? (
                <Distribution rows={overview.distribution} />
              ) : (
                <PlanChart
                  rows={overview[segment]}
                  label={segment === "plans" ? "Offres" : "Régions"}
                />
              )}
            </section>
          </>
        )
      ) : (
        <section className="surface single-chart">
          <div className="chart-heading">
            <div>
              <h2>Les cohortes dans le temps</h2>
              <p>Les résiliations observées sur les périodes historiques.</p>
            </div>
          </div>
          {history ? <HistoryChart rows={history} /> : !error && <Loading />}
        </section>
      )}
    </main>
  );
}
