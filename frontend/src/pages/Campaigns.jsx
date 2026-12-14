import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, RefreshCw } from "lucide-react";
import { number, request, when } from "../api";
import { Empty, Loading, Notice, PageHeading } from "../components/Interface";

export default function Campaigns() {
  const [data, setData] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function load() {
    setBusy(true);
    setError("");
    try {
      setData(await request("/campaigns"));
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    load();
  }, []);
  const total = (key) =>
    data?.summary.reduce((sum, row) => sum + Number(row[key] || 0), 0) || 0;
  const arm = (name) =>
    data?.summary.find((row) => row.arm === name)?.assigned || 0;
  return (
    <main className="workspace">
      <PageHeading
        section="Expérimentation"
        title="Campagne pilote"
        description="Conservez les contacts et les résultats, avec un groupe témoin défini avant l’intervention."
        action={
          <button className="outline-button" onClick={load} disabled={busy}>
            <RefreshCw size={15} className={busy ? "spin" : ""} />
            Actualiser
          </button>
        }
      />
      <Notice error={error} />
      {!data ? (
        <Loading />
      ) : (
        <>
          {total('simulated') > 0 && <section className="surface campaign-description" role="note"><h2>Démonstration — données simulées</h2><p>{number(total('simulated'))} inscriptions et leurs contacts/résultats sont simulés. Aucun contact réel n’a eu lieu. Ces lignes sont exclues du suivi mature et de toute évaluation d’efficacité.</p></section>}
          <div className="kpi-grid campaign-kpis">
            {[
              ["Clients inscrits", total("assigned")],
              ["Groupe de contact", arm("treatment")],
              ["Groupe témoin", arm("control")],
              ["Contacts enregistrés", total("contacted")],
            ].map(([label, value]) => (
              <article className="kpi-card" key={label}>
                <div className="kpi-top">
                  <span>{label}</span>
                </div>
                <strong>{number(value)}</strong>
              </article>
            ))}
          </div>
          <section className="surface campaign-description">
            <h2>Suivi manuel, distinct du laboratoire uplift</h2>
            <p>Ce pilote conserve les résultats saisis par l’équipe. Le modèle uplift du centre de décision apprend sur une autre expérience entièrement synthétique ; ces résultats manuels ne servent pas à l’entraîner.</p>
            <Link className="text-button" to="/decisions">Ouvrir le centre de décision <ArrowRight size={15}/></Link>
            <p>
              Chaque inscription attribue aléatoirement une probabilité de 20 %
              au groupe témoin. Ce groupe ne doit pas être contacté dans la
              campagne. Les affectations et événements sont conservés, même
              après une nouvelle publication des scores.
            </p>
            <p>
              Fenêtre de suivi : 30 jours. {number(total("mature"))}{" "}
              inscriptions ont un suivi mature, dont{" "}
              {number(total("mature_known"))} avec un résultat de
              renouvellement/résiliation renseigné. Aucun effet causal n’est
              estimé avec des données incomplètes ou trop récentes.
            </p>
            <Link className="text-button" to="/clients">
              Inscrire un client depuis sa fiche
              <ArrowRight size={15} />
            </Link>
          </section>
          <section className="surface campaign-table">
            <div className="block-heading">
              <div>
                <h2>Journal de la campagne</h2>
                <p>Les 200 inscriptions les plus récentes.</p>
              </div>
            </div>
            {!data.rows.length ? (
              <Empty>
                Aucun client inscrit. Ouvrez une fiche client pour commencer.
              </Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Client</th>
                      <th>Groupe</th>
                      <th>Inscription</th>
                      <th>Contact</th>
                      <th>Résultat</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((row) => (
                      <tr key={row.customer_id}>
                        <td>{row.customer_id}{row.simulated && <span className="tag">Simulé</span>}</td>
                        <td>
                          <span
                            className={`tag ${row.arm === "control" ? "control-tag" : ""}`}
                          >
                            {row.arm === "control" ? "Témoin" : "Contact"}
                          </span>
                        </td>
                        <td>{when(row.assigned_at)}</td>
                        <td>
                          {row.contacted_at
                            ? when(row.contacted_at)
                            : "Non enregistré"}
                        </td>
                        <td>
                          {
                            {
                              pending: "En attente",
                              retained: "Renouvelé",
                              churned: "Résilié",
                              no_response: "Sans réponse",
                            }[row.outcome]
                          }
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
