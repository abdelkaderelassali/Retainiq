import { useEffect, useState } from "react";
import { Calculator, FlaskConical, Play, Target } from "lucide-react";
import { number, percent, request, units, when } from "../api";
import {
  Empty,
  Loading,
  Notice,
  PageHeading,
  Tabs,
} from "../components/Interface";
import LiveTasks from "../components/LiveTasks";

export default function Decision() {
  const [data, setData] = useState(null),
    [tab, setTab] = useState("plan"),
    [busy, setBusy] = useState(""),
    [error, setError] = useState("");
  const [budget, setBudget] = useState(5000),
    [capacity, setCapacity] = useState(100),
    [months, setMonths] = useState(6),
    [margin, setMargin] = useState(70);
  const [filter, setFilter] = useState("selected");
  useEffect(() => {
    request("/decisions")
      .then((value) => {
        setData(value);
        if (value.plan) {
          setBudget(value.plan.params.budget);
          setCapacity(value.plan.params.capacity);
          setMonths(value.plan.params.months);
          setMargin(value.plan.params.margin * 100);
        }
      })
      .catch((e) => setError(e.message));
  }, []);
  async function build(event) {
    event.preventDefault();
    setBusy("plan");
    setError("");
    try {
      const result = await request("/decisions/plan", {
        method: "POST",
        body: JSON.stringify({
          budget: Number(budget),
          capacity: Number(capacity),
          months: Number(months),
          margin: Number(margin) / 100,
        }),
      });
      setData((value) => ({ ...value, plan: result.plan }));
      setFilter("selected");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  async function run() {
    setBusy("run");
    setError("");
    try {
      const result = await request("/decisions/run", {
        method: "POST",
        body: JSON.stringify({ plan_id: data.plan.id }),
      });
      setData((value) => ({ ...value, run: result.run }));
      setTab("campaign");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  const plan = data?.plan,
    model = data?.model,
    result = data?.run;
  const rows = filter === "selected" ? plan?.selected : plan?.recommendations;
  return (
    <main className="workspace decision-workspace">
      <PageHeading
        section="Décider · agir · mesurer"
        title="Centre de décision"
        description="Transformez votre budget en un plan de rétention, puis testez-le face à un groupe témoin."
      />
      <div className="decision-disclosure">
        <FlaskConical size={18} />
        <span>
          <strong>Laboratoire simulé.</strong> Uplift appris sur une expérience
          synthétique à quatre groupes. Coûts et gains sont des scénarios en
          unités monétaires ; aucun effet réel ni contact réel n’est démontré.
        </span>
      </div>
      <Notice error={error} />
      {!data ? (
        <Loading />
      ) : !model ? (
        <Empty>
          Le modèle uplift est en préparation. Revenez après l’entraînement.
        </Empty>
      ) : (
        <>
          <Tabs
            value={tab}
            onChange={setTab}
            label="Centre de décision"
            items={[
              ["plan", "Plan d’action"],
              ["campaign", "Résultats de campagne"],
              ["model", "Modèle uplift"],
              ["alerts", "Alertes temps réel"],
            ]}
          />
          {tab === "alerts" && <LiveTasks />}
          {tab === "plan" && (
            <>
              <form className="surface decision-controls" onSubmit={build}>
                <div className="block-heading">
                  <div>
                    <h2>Vos moyens, votre plan</h2>
                    <p>
                      Un plafond de dépenses et un nombre maximal de clients à
                      contacter.
                    </p>
                  </div>
                  <Calculator size={22} />
                </div>
                <div className="decision-inputs">
                  <label>
                    Budget disponible (u.)
                    <input
                      type="number"
                      min="0"
                      max="1000000"
                      step="0.01"
                      required
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                    />
                  </label>
                  <label>
                    Capacité de contact
                    <input
                      type="number"
                      min="0"
                      max="500"
                      step="1"
                      required
                      value={capacity}
                      onChange={(e) => setCapacity(e.target.value)}
                    />
                  </label>
                  <label>
                    Horizon de valeur (mois)
                    <input
                      type="number"
                      min="1"
                      max="24"
                      required
                      value={months}
                      onChange={(e) => setMonths(e.target.value)}
                    />
                  </label>
                  <label>
                    Marge brute (%)
                    <input
                      type="number"
                      min="1"
                      max="100"
                      required
                      value={margin}
                      onChange={(e) => setMargin(e.target.value)}
                    />
                  </label>
                </div>
                <div className="decision-form-footer">
                  <p>
                    Facturation : 8 u. · Support : 18 u. · Remise : 5 u. + 20 %
                    de l’abonnement × 3 mois, réservés intégralement.
                  </p>
                  <button
                    className="primary-button"
                    disabled={Boolean(busy)}
                    type="submit"
                  >
                    <Target size={16} />
                    {busy === "plan" ? "Calcul du plan…" : "Construire le plan"}
                  </button>
                </div>
              </form>
              {plan && (
                <>
                  <div className="decision-plan-heading">
                    <span>
                      Plan du {when(plan.created_at)} ·{" "}
                      {number(plan.eligible_customers)} clients éligibles
                    </span>
                    <button
                      className="outline-button"
                      disabled={
                        Boolean(busy) ||
                        !plan.selected.length ||
                        result?.plan_id === plan.id
                      }
                      onClick={run}
                    >
                      <Play size={15} />
                      {result?.plan_id === plan.id
                        ? "Campagne simulée exécutée"
                        : busy === "run"
                          ? "Simulation…"
                          : "Lancer la campagne simulée"}
                    </button>
                  </div>
                  <div className="kpi-grid">
                    <Metric
                      label="Gain net incrémental estimé"
                      value={units(plan.summary.net_value, 2)}
                      note="Après coûts · estimation synthétique"
                    />
                    <Metric
                      label="Budget engagé"
                      value={units(plan.summary.cost, 2)}
                      note={`${units(plan.params.budget - plan.summary.cost, 2)} disponibles`}
                    />
                    <Metric
                      label="Clients à contacter"
                      value={number(plan.summary.contacts)}
                      note={`sur ${number(plan.params.capacity)} places`}
                    />
                    <Metric
                      label="Rétentions supplémentaires estimées"
                      value={new Intl.NumberFormat("fr-FR", {
                        maximumFractionDigits: 1,
                      }).format(plan.summary.expected_retained)}
                      note="Somme des uplifts, pas une garantie"
                    />
                  </div>
                  <section className="surface decision-comparison">
                    <div className="block-heading">
                      <div>
                        <h2>Quelle stratégie emploie le mieux ce budget ?</h2>
                        <p>
                          Gain net attendu par le même modèle, sous les mêmes
                          contraintes.
                        </p>
                      </div>
                    </div>
                    <div className="decision-strategies">
                      {[
                        ["Plan de décision", plan.summary],
                        ["Risque seul", plan.risk_only],
                        ["Ciblage aléatoire", plan.random],
                      ].map(([label, row]) => (
                        <article key={label}>
                          <span>{label}</span>
                          <strong>{units(row.net_value, 2)}</strong>
                          <p>
                            {number(row.contacts)} contacts ·{" "}
                            {units(row.cost, 2)}
                          </p>
                          <div className="decision-value-track">
                            <i
                              style={{
                                width: `${(Math.max(0, row.net_value) / Math.max(1, plan.summary.net_value, plan.risk_only.net_value, plan.random.net_value)) * 100}%`,
                              }}
                            />
                          </div>
                        </article>
                      ))}
                    </div>
                    <p className="fine-print">
                      Aléatoire : moyenne de 100 tirages ; intervalle 10–90 %
                      des gains estimés : {units(plan.random.net_p10, 2)} à{" "}
                      {units(plan.random.net_p90, 2)}. Ce n’est pas un
                      intervalle de confiance de l’uplift.
                    </p>
                    <details>
                      <summary>Hypothèses et méthode de sélection</summary>
                      <p className="fine-print">
                        Gain net = uplift de rétention à 30 jours × abonnement
                        mensuel × marge × horizon − coût intégral.{" "}
                        {plan.comparison_note} Une action maximum par client.
                        Budget et capacité sont des plafonds ; les contacts à
                        valeur négative ne sont pas imposés.{" "}
                        {number(plan.no_action_count)} clients ont « Ne rien
                        faire » comme meilleure option ;{" "}
                        {number(plan.excluded_customers)} sont exclus car déjà
                        engagés dans une expérience. Solveur :{" "}
                        {plan.solver.method}. {plan.solver.note}
                      </p>
                    </details>
                  </section>
                  <section className="surface decision-table">
                    <div className="block-heading">
                      <div>
                        <h2>Une action, un coût, une valeur</h2>
                        <p>
                          {filter === "selected"
                            ? "Actions choisies sous vos contraintes."
                            : "Les 200 meilleures recommandations individuelles avant contrainte budgétaire."}
                        </p>
                      </div>
                      <select
                        aria-label="Afficher les recommandations"
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                      >
                        <option value="selected">Plan sélectionné</option>
                        <option value="all">
                          Recommandations individuelles
                        </option>
                      </select>
                    </div>
                    {!rows?.length ? (
                      <Empty>
                        Aucune action rentable et abordable. Préservez le budget
                        ou modifiez vos hypothèses.
                      </Empty>
                    ) : (
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Client</th>
                              <th>Risque de churn</th>
                              <th>Action proposée</th>
                              <th>Uplift estimé</th>
                              <th>Coût réservé</th>
                              <th>Gain net estimé</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rows.map((row) => (
                              <tr key={row.customer_id}>
                                <td>{row.customer_id}</td>
                                <td>{percent(row.churn_probability)}</td>
                                <td>
                                  <span className={`tag action-${row.action}`}>
                                    {row.action_label}
                                  </span>
                                </td>
                                <td>{(row.uplift * 100).toFixed(1)} pp</td>
                                <td>{units(row.cost, 2)}</td>
                                <td>{units(row.net_value, 2)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                </>
              )}
            </>
          )}
          {tab === "campaign" && (
            <>
              {!result ? (
                <Empty>
                  Construisez un plan puis lancez une campagne simulée pour
                  mesurer le résultat.
                </Empty>
              ) : (
                <>
                  <section className="surface campaign-description">
                    <h2>Expérience simulée · groupe témoin 20 %</h2>
                    <p>
                      {result.horizon} {result.note}
                    </p>
                    <p>
                      Plan : {result.plan_id} · {when(result.created_at)}. Les
                      témoins ne reçoivent aucune action et ne consomment aucun
                      budget.
                    </p>
                  </section>
                  <div className="kpi-grid">
                    <Metric
                      label="Rétention · groupe contact"
                      value={
                        result.retention_rates.treatment === null
                          ? "—"
                          : percent(result.retention_rates.treatment)
                      }
                      note={`${result.groups.treatment.retained} renouvelés / ${result.groups.treatment.n}`}
                    />
                    <Metric
                      label="Rétention · groupe témoin"
                      value={
                        result.retention_rates.control === null
                          ? "—"
                          : percent(result.retention_rates.control)
                      }
                      note={`${result.groups.control.retained} renouvelés / ${result.groups.control.n}`}
                    />
                    <Metric
                      label="Écart observé · simulation"
                      value={
                        result.difference === null
                          ? "Non estimable"
                          : `${(100 * result.difference).toFixed(1)} pp`
                      }
                      note={
                        result.difference_interval
                          ? `Intervalle conservateur : ${(result.difference_interval[0] * 100).toFixed(1)} à ${(result.difference_interval[1] * 100).toFixed(1)} pp`
                          : "Deux groupes sont nécessaires"
                      }
                    />
                    <Metric
                      label="Coût des actions simulées"
                      value={units(result.cost, 2)}
                      note="Aucune communication envoyée"
                    />
                  </div>
                  <section className="surface decision-table">
                    <div className="block-heading">
                      <div>
                        <h2>Journal de l’expérience</h2>
                        <p>
                          Toutes les lignes ci-dessous sont simulées.
                          Affectations et résultats conservés.
                        </p>
                      </div>
                    </div>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Client</th>
                            <th>Groupe</th>
                            <th>Action exécutée</th>
                            <th>Coût</th>
                            <th>Résultat à J+30</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.rows.map((row) => (
                            <tr key={row.customer_id}>
                              <td>
                                {row.customer_id}
                                <span className="tag">Simulé</span>
                              </td>
                              <td>
                                {row.arm === "control" ? "Témoin" : "Contact"}
                              </td>
                              <td>{row.action_label}</td>
                              <td>{units(row.cost, 2)}</td>
                              <td>
                                {row.outcome === "retained"
                                  ? "Renouvelé"
                                  : "Résilié"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                </>
              )}
            </>
          )}
          {tab === "model" && (
            <>
              <section className="surface campaign-description">
                <span className="section-label">
                  Uplift · données synthétiques
                </span>
                <h2>Qui répond à quelle action ?</h2>
                <p>
                  Quatre modèles de rétention apprennent sur des groupes tirés
                  au hasard. Pour chaque action : uplift = P(rétention | action,
                  profil) − P(rétention | aucune action, profil). Une
                  probabilité de churn élevée ne signifie pas qu’une
                  intervention sera utile.
                </p>
                <p>
                  Simulation : les problèmes de paiement répondent davantage à
                  la facturation ; les demandes de support et la baisse d’usage
                  au support ; les abonnements chers à contrat court à la
                  remise. Un contact non pertinent peut avoir un effet négatif.
                  Ces mécanismes sont des hypothèses déclarées du générateur.
                </p>
                <p>
                  {number(model.train_count)} observations d’entraînement ·{" "}
                  {number(model.test_count)} de test indépendantes · propension
                  de 25 % par action. Une seule issue factuelle par client est
                  utilisée pour entraîner ; aucun résultat de campagne du site
                  n’est utilisé pour réentraîner.
                </p>
                <p className="fine-print">
                  {model.note} Version {model.version}. L’incertitude
                  individuelle n’est pas estimée ; les faibles uplifts peuvent
                  être du bruit.
                </p>
              </section>
              <section className="surface decision-table">
                <div className="block-heading">
                  <h2>Évaluation sur test synthétique</h2>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Groupe</th>
                        <th>Entraînement</th>
                        <th>Test factuel</th>
                        <th>Brier factuel</th>
                      </tr>
                    </thead>
                    <tbody>
                      {model.diagnostics.map((row) => (
                        <tr key={row.action}>
                          <td>
                            {
                              data.actions.find(
                                (action) => action.id === row.action,
                              )?.label
                            }
                          </td>
                          <td>{number(row.train_count)}</td>
                          <td>{number(row.test_count)}</td>
                          <td>{row.factual_test_brier.toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="fine-print">
                  RMSE d’uplift contre le mécanisme connu sur test :{" "}
                  {model.oracle_uplift_rmse.toFixed(4)}. Valeur de la politique
                  apprise sous le mécanisme connu :{" "}
                  {units(model.oracle_policy_net_per_client, 2)}/client, contre{" "}
                  {units(model.oracle_best_net_per_client, 2)} pour l’oracle.
                  Sans contrainte de budget, marge 70 %, horizon 6 mois ;
                  uniquement pour contrôler cette simulation.
                </p>
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}
function Metric({ label, value, note }) {
  return (
    <article className="kpi-card">
      <div className="kpi-top">
        <span>{label}</span>
      </div>
      <strong>{value}</strong>
      <p className="fine-print">{note}</p>
    </article>
  );
}
