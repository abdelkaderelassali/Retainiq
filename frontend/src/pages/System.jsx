import { useEffect, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import { number, request, when } from "../api";
import { Loading, Notice, PageHeading } from "../components/Interface";

export default function System() {
  const [system, setSystem] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function load() {
    setBusy(true);
    setError("");
    try {
      setSystem(await request("/system"));
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    load();
  }, []);
  return (
    <main className="workspace">
      <PageHeading
        section="Plateforme"
        title="État de la plateforme"
        description="Vérifiez les connexions et la dernière publication du pipeline."
        action={
          <button className="outline-button" disabled={busy} onClick={load}>
            <RefreshCw size={15} className={busy ? "spin" : ""} />
            Actualiser
          </button>
        }
      />
      <Notice error={error} />
      <div className="infrastructure-grid">
        <section className="surface service-list">
          <div className="block-heading">
            <div>
              <h2>Services connectés</h2>
              <p>Disponibilité vérifiée à la demande</p>
            </div>
          </div>
          {busy && !system ? (
            <Loading />
          ) : (
            system?.services.map((service) => (
              <div className="service-row" key={service.name}>
                <strong>{service.name}</strong>
                <span
                  className={`service-state ${service.online ? "good" : "bad"}`}
                >
                  <i />
                  {service.online ? "Opérationnel" : "Indisponible"}
                </span>
              </div>
            ))
          )}
        </section>
        <section className="surface training-card">
          <span className="section-label">Dernière publication</span>
          <h2>{when(system?.last_run?.completed_at)}</h2>
          <dl>
            <div>
              <dt>Observations reçues</dt>
              <dd>{number(system?.last_run?.input_count)}</dd>
            </div>
            <div>
              <dt>Observations validées</dt>
              <dd>{number(system?.last_run?.valid_count)}</dd>
            </div>
            <div>
              <dt>En quarantaine</dt>
              <dd>{number(system?.last_run?.rejected_count)}</dd>
            </div>
          </dl>
        </section>
      </div>
      {system?.last_run?.metrics?.rejected_examples?.length > 0 && <section className="surface campaign-description"><h2>Preuve de rejet — quarantaine</h2>{system.last_run.metrics.rejected_examples.map(row=><p key={row.snapshot_id}><strong>{row.snapshot_id}</strong> · {row.rejection_reason || 'Identité, date ou cible invalide'} · source : {row.source}. {row.snapshot_id.startsWith('demo-invalid-') && 'Injection volontaire de démonstration (simulée).'} Exclue des données validées et du scoring.</p>)}</section>}
      <section className="surface tool-links">
        <h2>Outils de la plateforme</h2>
        {[
          ["Airflow", "Orchestration du pipeline", "http://localhost:8080"],
          [
            "MLflow",
            "Expériences et versions du modèle",
            "http://localhost:5000",
          ],
          ["Grafana", "Monitoring des flux", "http://localhost:3000"],
        ].map(([label, description, url]) => (
          <a key={label} href={url} target="_blank" rel="noreferrer">
            <div>
              <strong>{label}</strong>
              <span>{description}</span>
            </div>
            <ExternalLink size={16} />
          </a>
        ))}
      </section>
    </main>
  );
}
