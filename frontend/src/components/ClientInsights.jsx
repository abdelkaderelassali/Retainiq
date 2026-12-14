import { useEffect, useState } from "react";
import { Check, Lightbulb, LoaderCircle, UserCheck } from "lucide-react";
import { percent, request, when } from "../api";
import { Notice } from "./Interface";

export function ExplainScore({ customer }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function load() {
    setBusy(true);
    setError("");
    try {
      const data = await request(
        `/explanations?snapshot_id=${encodeURIComponent(customer.snapshot_id)}`,
      );
      if (data.model_version !== customer.model_version)
        throw new Error(
          "Le score a été actualisé. Fermez puis rouvrez la fiche pour expliquer la nouvelle version.",
        );
      setResult(data);
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  const maximum = result
    ? Math.max(
        ...result.contributions.map((item) => Math.abs(item.contribution)),
        0.000001,
      )
    : 1;
  return (
    <section className="drawer-section">
      <h3>Contributions au score</h3>
      <p className="fine-print">
        SHAP explique les variations du score par rapport à une référence
        d’entraînement. Ces contributions ne sont pas des causes.
      </p>
      <Notice error={error} />
      {!result ? (
        <button
          className="outline-button insight-button"
          onClick={load}
          disabled={busy}
        >
          {busy ? (
            <LoaderCircle className="spin" size={15} />
          ) : (
            <Lightbulb size={15} />
          )}{" "}
          {busy ? "Calcul des contributions…" : "Expliquer ce score"}
        </button>
      ) : (
        <>
          <div className="shap-summary">
            <span>
              Référence<strong>{percent(result.base_value)}</strong>
            </span>
            <span>
              Score expliqué<strong>{percent(result.prediction)}</strong>
            </span>
          </div>
          <div className="shap-list">
            {result.contributions.map((item) => (
              <div key={item.feature} className="shap-row">
                <div>
                  <span>{item.label}</span>
                  <small>
                    Valeur observée : {Number(item.value.toFixed(3))}
                  </small>
                </div>
                <div className="shap-track">
                  <i
                    className={item.contribution >= 0 ? "positive" : "negative"}
                    style={{
                      width: `${(Math.abs(item.contribution) / maximum) * 50}%`,
                      left:
                        item.contribution >= 0
                          ? "50%"
                          : `${50 - (Math.abs(item.contribution) / maximum) * 50}%`,
                    }}
                  />
                </div>
                <strong
                  className={item.contribution >= 0 ? "positive" : "negative"}
                >
                  {item.contribution >= 0 ? "+" : ""}
                  {(item.contribution * 100).toFixed(1)} pp
                </strong>
              </div>
            ))}
          </div>
          <p className="fine-print">
            Contributions en points de probabilité. Référence + contributions =
            score. SHAP par permutations ; {result.background_rows} observations
            de référence ; masquage indépendant des variables.
          </p>
        </>
      )}
    </section>
  );
}

export function CampaignTracking({ customer }) {
  const [assignment, setAssignment] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState("pending");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    let active = true;
    request(
      `/campaigns/client?customer_id=${encodeURIComponent(customer.customer_id)}`,
    )
      .then((data) => {
        if (active) {
          setAssignment(data.assignment);
          setOutcome(data.assignment?.outcome || "pending");
          setLoaded(true);
        }
      })
      .catch((error) => {
        if (active) setError(error.message);
      });
    return () => {
      active = false;
    };
  }, [customer.customer_id]);
  async function action(path, body) {
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const data = await request(`/campaigns/${path}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setAssignment(data.assignment);
      setOutcome(data.assignment.outcome);
      setSaved(true);
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="drawer-section campaign-tracking">
      <h3>Suivi de rétention</h3>
      {assignment?.simulated && <p className="fine-print">Démonstration simulée : contact et résultat fictifs, exclus des évaluations d’efficacité.</p>}
      <Notice error={error} />
      {!assignment ? (
        <>
          <p className="fine-print">
            Inscription dans un pilote aléatoire : 80 % de probabilité dans le
            groupe de contact, 20 % dans le groupe témoin. Le groupe est fixé
            avant toute intervention.
          </p>
          <button
            className="outline-button insight-button"
            disabled={!loaded || busy}
            onClick={() =>
              action("enroll", { snapshot_id: customer.snapshot_id })
            }
          >
            <UserCheck size={15} />
            {busy ? "Inscription…" : "Ajouter à la campagne pilote"}
          </button>
        </>
      ) : (
        <>
          <div className={`campaign-arm ${assignment.arm}`}>
            <strong>
              {assignment.arm === "control"
                ? "Groupe témoin - ne pas contacter"
                : "Groupe de contact"}
            </strong>
            <span>Attribué le {when(assignment.assigned_at)}</span>
          </div>
          {assignment.arm === "treatment" && (
            <button
              className="outline-button insight-button"
              disabled={busy || Boolean(assignment.contacted_at)}
              onClick={() =>
                action("contact", {
                  customer_id: customer.customer_id,
                  idempotency_key: crypto.randomUUID(),
                })
              }
            >
              <Check size={15} />
              {assignment.contacted_at
                ? `Contact enregistré le ${when(assignment.contacted_at)}`
                : "Marquer comme contacté"}
            </button>
          )}
          <form
            className="outcome-form"
            onSubmit={(event) => {
              event.preventDefault();
              action("outcome", {
                customer_id: customer.customer_id,
                outcome,
                idempotency_key: crypto.randomUUID(),
              });
            }}
          >
            <label htmlFor="client-outcome">Résultat observé</label>
            <div>
              <select
                id="client-outcome"
                value={outcome}
                onChange={(event) => {
                  setOutcome(event.target.value);
                  setSaved(false);
                }}
              >
                <option value="pending">En attente</option>
                <option value="retained">Renouvelé</option>
                <option value="churned">Résilié</option>
                <option value="no_response">Sans réponse</option>
              </select>
              <button className="outline-button" disabled={busy} type="submit">
                Enregistrer
              </button>
            </div>
          </form>
          {saved && (
            <p className="saved-message" role="status">
              Suivi enregistré.
            </p>
          )}
          <p className="fine-print">
            Enregistrement manuel uniquement : aucun message n’est envoyé. Les
            résultats restent séparés des labels d’entraînement. Une comparaison
            causale exige un suivi mature et un traitement des résultats
            manquants.
          </p>
        </>
      )}
    </section>
  );
}
