import { ArrowRight } from "lucide-react";
import { percent, signals, units, when } from "../api";
import { Drawer, Empty, Loading } from "./Interface";
import { CampaignTracking, ExplainScore } from "./ClientInsights";
import NextAction from './NextAction';

export function CustomerTable({ rows, loading, onSelect }) {
  if (loading) return <Loading />;
  if (!rows.length)
    return <Empty>Aucun client ne correspond à votre sélection.</Empty>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Client</th>
            <th>Offre</th>
            <th>Risque à 30 jours</th>
            <th>Valeur estimée</th>
            <th>
              <span className="visually-hidden">Détail</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.snapshot_id}>
              <td>
                <button className="customer-link" onClick={() => onSelect(row)}>
                  {row.customer_id}
                </button>
                <small className="cell-secondary">{row.region}</small>
              </td>
              <td>{row.plan}</td>
              <td>
                <span
                  className={`risk-pill ${row.risk_band === "High" ? "high" : ""}`}
                >
                  <i />
                  {percent(row.churn_probability)}
                </span>
              </td>
              <td>{units(row.retention_value, 2)}</td>
              <td>
                <button
                  className="row-open"
                  aria-label={`Voir ${row.customer_id}`}
                  onClick={() => onSelect(row)}
                >
                  <ArrowRight size={16} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function CustomerDetail({ customer, onClose }) {
  return (
    <Drawer
      title={customer.customer_id}
      eyebrow="Fiche client"
      onClose={onClose}
    >
      <div className="customer-risk">
        <span>Probabilité de résiliation à 30 jours</span>
        <strong>{percent(customer.churn_probability)}</strong>
        <span
          className={`risk-pill ${customer.risk_band === "High" ? "high" : ""}`}
        >
          {customer.risk_band === "High" ? "Risque élevé" : "Sous le seuil"}
        </span>
      </div>
      <div className="detail-grid">
        <span>
          Offre<b>{customer.plan}</b>
        </span>
        <span>
          Région<b>{customer.region}</b>
        </span>
        <span>
          Frais mensuels<b>{units(customer.monthly_fee, 2)}</b>
        </span>
        <span>
          Valeur de rétention estimée
          <b>{units(customer.retention_value, 2)}</b>
        </span>
      </div>
      <ExplainScore customer={customer} />
      <NextAction customer={customer}/>
      <div className="drawer-section">
        <h3>Signaux de revue</h3>
        <ul className="signal-list">
          {signals(customer.signals).map((signal) => (
            <li key={signal}>{signal}</li>
          ))}
        </ul>
        <p className="fine-print">
          Ces signaux servent à préparer une revue humaine. Ils ne démontrent
          pas la cause d’une résiliation.
        </p>
      </div>
      <CampaignTracking customer={customer} />
      <div className="drawer-section">
        <span className="section-label">
          OBSERVATION DU {customer.observation_date}
        </span>
        <p className="fine-print">
          Score publié le {when(customer.scored_at)}.
        </p>
      </div>
    </Drawer>
  );
}
