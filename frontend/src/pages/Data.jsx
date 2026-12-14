import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  Database,
  FileSpreadsheet,
  Search,
  Upload,
  X,
} from "lucide-react";
import Papa from "papaparse";
import { number, request, when } from "../api";
import {
  Drawer,
  Empty,
  Loading,
  Notice,
  PageHeading,
  Tabs,
} from "../components/Interface";

const NAMES = {
  customer_snapshots: "Observations clients",
  history: "Historique des abonnements",
  cdc: "Événements en direct",
  snapshots: "Observations validées",
  features: "Variables du modèle",
  cube: "Indicateurs historiques",
  predictions: "Prédictions de résiliation",
};

export default function Data({ overview, online }) {
  const [tab, setTab] = useState("sources");
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [catalog, setCatalog] = useState(null);
  const [search, setSearch] = useState("");
  const [dataset, setDataset] = useState(null);
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const fileInput = useRef(null);
  useEffect(() => {
    if (catalogOpen && !catalog)
      request("/catalog")
        .then(setCatalog)
        .catch((error) => setError(error.message));
  }, [catalogOpen, catalog]);
  function upload(event) {
    const selected = event.target.files?.[0];
    event.target.value = "";
    if (!selected) return;
    setError("");
    if (
      !selected.name.toLowerCase().endsWith(".csv") ||
      selected.size > 5 * 1024 * 1024
    ) {
      setError("Choisissez un fichier CSV de 5 Mo maximum.");
      return;
    }
    Papa.parse(selected, {
      header: true,
      skipEmptyLines: true,
      preview: 101,
      complete: (result) => {
        if (
          result.errors.length ||
          !result.meta.fields?.length ||
          result.meta.fields.length > 40
        ) {
          setError("Le CSV est invalide ou contient plus de 40 colonnes.");
          return;
        }
        setFile({
          name: selected.name,
          columns: result.meta.fields,
          rows: result.data.slice(0, 100),
        });
      },
      error: () => setError("Impossible de lire le fichier."),
    });
  }
  const matches =
    catalog?.filter((entry) =>
      `${NAMES[entry.name]} ${JSON.stringify(entry)}`
        .toLowerCase()
        .includes(search.toLowerCase()),
    ) || [];
  return (
    <main className="workspace focused-page">
      <PageHeading
        section="Données"
        title="Sources de données"
        description="Gérez les sources publiées et prévisualisez vos fichiers locaux."
      />
      <Tabs
        label="Gestion des données"
        value={tab}
        onChange={(value) => {
          setTab(value);
          setError("");
        }}
        items={[
          ["sources", "Sources connectées"],
          ["files", "Fichiers CSV"],
        ]}
      />
      <Notice error={error} />
      {tab === "sources" ? (
        <>
          <section className="surface connection-card">
            <div className="dataset-icon">
              <Database size={23} />
            </div>
            <div className="connection-info">
              <h2>Abonnements clients</h2>
              <p>PostgreSQL · Données publiées du pipeline</p>
              <span>
                {number(overview?.summary.customers)} clients · Dernière
                publication {when(overview?.last_run?.completed_at)}
              </span>
            </div>
            <span className={`service-state ${online ? "good" : "bad"}`}>
              <i />
              {online ? "Connecté" : "Indisponible"}
            </span>
          </section>
          <button
            className="catalog-toggle"
            aria-expanded={catalogOpen}
            onClick={() => setCatalogOpen(!catalogOpen)}
          >
            <span>
              <Database size={15} />
              Explorer le catalogue de données
            </span>
            <ChevronDown size={16} className={catalogOpen ? "rotated" : ""} />
          </button>
          {catalogOpen && (
            <section className="surface catalog-list">
              <div className="search-field">
                <Search size={15} />
                <input
                  aria-label="Rechercher un jeu de données"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Rechercher un jeu de données…"
                />
              </div>
              {!catalog ? (
                !error && <Loading />
              ) : !matches.length ? (
                <Empty>
                  Aucun jeu de données ne correspond à votre recherche.
                </Empty>
              ) : (
                matches.map((entry) => (
                  <button
                    className="dataset-row"
                    key={`${entry.layer}-${entry.name}`}
                    onClick={() => setDataset(entry)}
                  >
                    <div>
                      <strong>{NAMES[entry.name] || entry.name}</strong>
                      <span>{entry.name}</span>
                    </div>
                    <span
                      className={`layer-tag layer-${entry.layer.toLowerCase()}`}
                    >
                      {entry.layer}
                    </span>
                    <ArrowRight size={15} />
                  </button>
                ))
              )}
            </section>
          )}
        </>
      ) : (
        <>
          <input
            type="file"
            ref={fileInput}
            accept=".csv,text/csv"
            onChange={upload}
            className="visually-hidden"
            aria-label="Importer un fichier CSV"
          />
          {!file ? (
            <button
              className="upload-zone surface single-upload"
              onClick={() => fileInput.current?.click()}
            >
              <div className="large-icon">
                <Upload size={24} />
              </div>
              <h3>Un fichier à explorer ?</h3>
              <p>Prévisualisez son contenu avant de poursuivre.</p>
              <span className="outline-button">
                Choisir un fichier CSV
                <ArrowRight size={15} />
              </span>
              <small>CSV · 5 Mo maximum</small>
            </button>
          ) : (
            <section className="surface file-preview">
              <div className="panel-heading">
                <div>
                  <span className="section-label">Aperçu du fichier</span>
                  <h3>
                    <FileSpreadsheet size={18} /> {file.name}
                  </h3>
                </div>
                <button
                  className="icon-button"
                  aria-label="Retirer le fichier"
                  onClick={() => setFile(null)}
                >
                  <X size={18} />
                </button>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {file.columns.map((column) => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {file.rows.map((row, index) => (
                      <tr key={index}>
                        {file.columns.map((column) => (
                          <td key={column}>{String(row[column] ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fine-print">Jusqu’à 100 lignes affichées.</p>
            </section>
          )}
          <p className="local-file-note">
            Le fichier reste dans votre navigateur. Cet aperçu ne l’ajoute pas
            au pipeline et ne calcule pas de prédictions.
          </p>
        </>
      )}
      {dataset && (
        <Drawer
          title={NAMES[dataset.name] || dataset.name}
          eyebrow={`${dataset.layer.toUpperCase()} · ${dataset.name}`}
          onClose={() => setDataset(null)}
        >
          <p className="dataset-description">
            {dataset.description || dataset.grain}
          </p>
          <div className="detail-grid">
            <span>
              Responsable<b>{dataset.owner}</b>
            </span>
            <span>
              Conservation cible<b>{dataset.retention_policy_days} jours</b>
            </span>
          </div>
          {dataset.schema && (
            <div className="drawer-section">
              <h3>Schéma</h3>
              <div className="schema-list">
                {Object.entries(dataset.schema).map(([column, type]) => (
                  <div key={column}>
                    <code>{column}</code>
                    <span>{type}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <details className="model-details">
            <summary>
              Traçabilité et politique
              <ChevronDown size={14} />
            </summary>
            <p className="fine-print">Emplacement : {dataset.location}</p>
            {dataset.upstream && (
              <p className="fine-print">
                Sources : {dataset.upstream.join(", ")}
              </p>
            )}
            {dataset.downstream && (
              <p className="fine-print">
                Consommateurs : {dataset.downstream.join(", ")}
              </p>
            )}
            <p className="fine-print">
              Les durées de conservation sont des objectifs documentés ; leur
              suppression automatique reste à mettre en place.
            </p>
          </details>
        </Drawer>
      )}
    </main>
  );
}
