import { useEffect, useState } from "react";
import { Check, RefreshCw } from "lucide-react";
import { request, percent, when } from "../api";
import { Empty, Notice } from "./Interface";
export default function LiveTasks() {
  const [data, setData] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const value = await request("/alerts");
        if (active) {
          setData(value);
          setError("");
        }
      } catch (e) {
        if (active) setError(e.message);
      }
    }
    load();
    const timer = setInterval(load, 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  async function complete(id) {
    setBusy(id);
    try {
      await request("/alerts/complete", {
        method: "POST",
        body: JSON.stringify({ task_id: id }),
      });
      setData(await request("/alerts"));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <section className="surface campaign-description">
        <span className="section-label">KAFKA → SCORE → TÂCHE</span>
        <h2>Échec de paiement, revue immédiate</h2>
        <p>
          Un événement explicite d’échec de paiement déclenche un score calibré
          et une tâche de facturation, sans attendre la publication planifiée du
          portefeuille. Ce score événementiel est une estimation de risque ; la
          tâche reste soumise à la revue de l’équipe.
        </p>
        <p className="fine-print">
          Démonstration sur données synthétiques. Aucun paiement, remise ou
          message réel n’est exécuté. Liste actualisée toutes les 3 secondes.{" "}
          {data?.note}
        </p>
      </section>
      <Notice error={error} />
      <section className="surface decision-table">
        <div className="block-heading">
          <div>
            <h2>File de tâches événementielles</h2>
            <p>
              {data?.rows.filter((row) => row.status === "open").length || 0} à
              traiter · latence mesurée de la source CDC à la création de tâche
            </p>
          </div>
          <RefreshCw size={17} />
        </div>
        {!data?.rows.length ? (
          <Empty>
            Aucun échec de paiement explicite reçu. Le consommateur Kafka est
            indépendant du cycle Spark.
          </Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Score événementiel</th>
                  <th>Action de revue</th>
                  <th>Latence source → tâche</th>
                  <th>Reçue</th>
                  <th>État</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <tr key={row.task_id}>
                    <td>
                      {row.customer_id}
                      <span className="tag">Simulé</span>
                    </td>
                    <td>{percent(row.risk)}</td>
                    <td>
                      <span title={row.recommendation}>
                        Assistance facturation
                      </span>
                    </td>
                    <td>{Number(row.latency_seconds).toFixed(2)} s</td>
                    <td>{when(row.created_at)}</td>
                    <td>
                      <button
                        className="outline-button"
                        disabled={row.status === "done" || busy === row.task_id}
                        onClick={() => complete(row.task_id)}
                      >
                        <Check size={14} />
                        {row.status === "done" ? "Traitée" : "Marquer traitée"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
