import { useEffect, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  UsersRound,
  ShieldAlert,
  Wallet,
  Target,
  ArrowUpRight,
  Database,
  CircleCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { number, percent, request, units, when } from "../api";
import { Distribution, PlanChart } from "../components/Charts";
import { Loading, Notice, PageHeading } from "../components/Interface";
import { CustomerDetail } from "../components/Customers";

export default function Overview({ overview }) {
  const [priorities, setPriorities] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    request("/predictions?positive_only=1&limit=5")
      .then((data) => setPriorities(data.rows))
      .catch((error) => setError(error.message));
  }, [overview?.last_run?.completed_at]);
  if (!overview)
    return (
      <main className="workspace">
        <PageHeading
          title="Vue d’ensemble"
          description="Votre espace de pilotage de la rétention."
        />
        <Loading />
      </main>
    );
  const { summary, last_run } = overview;
  const cards = [
    [
      "Clients analysés",
      number(summary.customers),
      UsersRound,
      "Observations publiées",
      "purple",
    ],
    [
      "Clients à haut risque",
      number(summary.high_risk),
      ShieldAlert,
      `${percent(summary.high_risk / Math.max(summary.customers, 1))} du portefeuille · seuil ≥ ${percent(overview.model?.threshold)}`,
      "orange",
    ],
    [
      "Frais mensuels à risque",
      units(summary.fees_at_risk),
      Wallet,
      "Pondérés par la probabilité¹",
      "blue",
    ],
    [
      "Opportunités de rétention",
      number(summary.actionable),
      Target,
      "Valeur estimée positive",
      "green",
    ],
  ];
  return (
    <main className="workspace dashboard-page">
      <PageHeading
        section="Pilotage"
        title="Vue d’ensemble"
        description="Suivez le risque de résiliation et concentrez vos efforts sur les bons clients."
        action={
          <Link className="primary-button" to="/decisions">
            Composer un plan d’action
            <ArrowRight size={16} />
          </Link>
        }
      />
      <Notice error={error} />
      <div className="kpi-grid">
        {cards.map(([label, value, Icon, note, color]) => (
          <article className="kpi-card" key={label}>
            <div className="kpi-top">
              <span>{label}</span>
              <span className={`kpi-icon ${color}`}>
                <Icon size={18} />
              </span>
            </div>
            <strong>{value}</strong>
            <p>{note}</p>
          </article>
        ))}
      </div>
      <div className="overview-grid">
        <section className="surface overview-risk">
          <div className="block-heading">
            <div>
              <h2>Le risque dans votre portefeuille</h2>
              <p>Probabilité de résiliation dans les 30 prochains jours</p>
            </div>
            <Link to="/analyses" className="small-link">
              Explorer
              <ArrowUpRight size={14} />
            </Link>
          </div>
          <Distribution
            rows={overview.distribution}
            threshold={overview.model?.threshold}
          />
          <div className="chart-bottom">
            <span>Probabilité moyenne</span>
            <strong>{percent(summary.mean_risk)}</strong>
          </div>
        </section>
        <section className="surface priority-panel">
          <div className="block-heading">
            <div>
              <h2>À examiner en priorité</h2>
              <p>Classés par valeur de rétention estimée</p>
            </div>
          </div>
          <div className="priority-list">
            {priorities.map((row, index) => (
              <button
                key={row.snapshot_id}
                onClick={() => setSelected(row)}
                className="priority-row"
              >
                <span className="priority-rank">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="priority-person">
                  <strong>{row.customer_id}</strong>
                  <span>
                    {row.plan} · {row.region}
                  </span>
                </span>
                <span className="priority-risk">
                  {percent(row.churn_probability)}
                  <small>risque</small>
                </span>
                <span className="priority-economics">
                  <strong>Valeur : {units(row.retention_value, 2)}</strong>
                  <small>Abonnement : {units(row.monthly_fee, 2)}/mois</small>
                </span>
                <ArrowRight size={14} />
              </button>
            ))}
          </div>
          <Link to="/clients?priority=1" className="panel-link">
            Ouvrir la liste complète
            <ArrowRight size={15} />
          </Link>
        </section>
      </div>
      <div className="publication-strip">
        <span className="publication-icon">
          <CircleCheck size={18} />
        </span>
        <div>
          <strong>Dernière publication des données</strong>
          <span>
            {when(last_run?.completed_at)} · {number(last_run?.valid_count)}{" "}
            observations validées
          </span>
        </div>
        <Link to="/donnees">
          Voir la source
          <ArrowRight size={14} />
        </Link>
      </div>
      <p className="dashboard-footnote">
        ¹ Unités monétaires du jeu de données. Les frais à risque et la valeur
        de rétention sont des estimations de scénario. Données synthétiques.
      </p>
      {selected && (
        <CustomerDetail customer={selected} onClose={() => setSelected(null)} />
      )}
    </main>
  );
}
