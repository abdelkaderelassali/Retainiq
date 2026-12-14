import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowDownToLine,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { number, request } from "../api";
import { Notice, PageHeading } from "../components/Interface";
import { CustomerDetail, CustomerTable } from "../components/Customers";

export default function Clients({ overview }) {
  const [params] = useSearchParams();
  const priority = params.get("priority") === "1";
  const [filters, setFilters] = useState({
    plan: "",
    region: "",
    min_risk: "0",
    positive_only: priority ? "1" : "0",
  });
  const [sort, setSort] = useState(priority ? "value" : "risk");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [text, setText] = useState(params.get("q") || "");
  const [search, setSearch] = useState(params.get("q") || "");
  const [advanced, setAdvanced] = useState(false);
  const [data, setData] = useState({ rows: [], total: 0 });
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  useEffect(() => {
    if (text === search) return;
    const timer = setTimeout(() => {
      setSearch(text);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [text, search]);
  const query = new URLSearchParams({
    ...filters,
    search,
    sort,
    page: String(page),
    page_size: String(size),
  }).toString();
  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    request(`/customers?${query}`)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((error) => {
        if (active) setError(error.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [query, overview?.last_run?.completed_at]);
  function change(name, value) {
    setFilters({ ...filters, [name]: value });
    setPage(1);
  }
  const activeFilters = Boolean(
    filters.plan ||
    filters.region ||
    filters.min_risk !== "0" ||
    filters.positive_only === "1",
  );
  const lastPage = Math.max(Math.ceil(data.total / size), 1);
  return (
    <main className="workspace">
      <PageHeading
        section="Gestion du portefeuille"
        title="Clients"
        description="Recherchez un abonné, évaluez son risque et préparez votre revue de rétention."
        action={
          <a className="primary-button" href={`/api/export.csv?${query}`}>
            <ArrowDownToLine size={15} />
            Exporter les clients
          </a>
        }
      />
      <Notice error={error} />
      <section className="surface client-workspace">
        <div className="client-toolbar">
          <div className="search-field">
            <Search size={17} />
            <input
              aria-label="Rechercher un client"
              placeholder="Rechercher un identifiant ou une région…"
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </div>
          <select
            aria-label="Trier les clients"
            value={sort}
            onChange={(event) => {
              setSort(event.target.value);
              setPage(1);
            }}
          >
            <option value="risk">Risque le plus élevé</option>
            <option value="value">Valeur de rétention</option>
            <option value="fee">Frais mensuels</option>
          </select>
          <button
            className={`filter-toggle ${activeFilters ? "has-filters" : ""}`}
            aria-expanded={advanced}
            onClick={() => setAdvanced(!advanced)}
          >
            <SlidersHorizontal size={15} />
            Filtres{activeFilters && <span className="filter-dot" />}
          </button>
        </div>
        {advanced && (
          <div className="advanced-filters">
            <label>
              Offre
              <select
                aria-label="Offre"
                value={filters.plan}
                onChange={(event) => change("plan", event.target.value)}
              >
                <option value="">Toutes les offres</option>
                {overview?.options.plans?.map((plan) => (
                  <option key={plan}>{plan}</option>
                ))}
              </select>
            </label>
            <label>
              Région
              <select
                aria-label="Région"
                value={filters.region}
                onChange={(event) => change("region", event.target.value)}
              >
                <option value="">Toutes les régions</option>
                {overview?.options.regions?.map((region) => (
                  <option key={region}>{region}</option>
                ))}
              </select>
            </label>
            <label>
              Risque minimum
              <select
                aria-label="Risque minimum"
                value={filters.min_risk}
                onChange={(event) => change("min_risk", event.target.value)}
              >
                {[
                  [0, "Tous les niveaux"],
                  [0.25, "25 % et plus"],
                  [0.5, "50 % et plus"],
                  [0.75, "75 % et plus"],
                ].map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="checkbox-filter">
              <input
                type="checkbox"
                checked={filters.positive_only === "1"}
                onChange={(event) =>
                  change("positive_only", event.target.checked ? "1" : "0")
                }
              />
              Valeur positive uniquement
            </label>
            <button
              className="text-button"
              onClick={() => {
                setFilters({
                  plan: "",
                  region: "",
                  min_risk: "0",
                  positive_only: "0",
                });
                setText("");
                setPage(1);
              }}
            >
              Réinitialiser
            </button>
          </div>
        )}
        <div className="list-label">
          <span>Portefeuille clients</span>
          <span>
            {busy ? "Chargement…" : `${number(data.total)} clients trouvés`}
          </span>
        </div>
        <CustomerTable rows={data.rows} loading={busy} onSelect={setSelected} />
        <div className="pagination">
          <div>
            <span>
              {data.total
                ? `${number((page - 1) * size + 1)}–${number(Math.min(page * size, data.total))}`
                : "0"}
            </span>{" "}
            sur {number(data.total)} clients
          </div>
          <div className="pagination-controls">
            <select
              aria-label="Clients par page"
              value={size}
              onChange={(event) => {
                setSize(Number(event.target.value));
                setPage(1);
              }}
            >
              {[20, 50, 100].map((value) => (
                <option value={value} key={value}>
                  {value} par page
                </option>
              ))}
            </select>
            <button
              aria-label="Page précédente"
              disabled={page === 1 || busy}
              onClick={() => setPage(page - 1)}
            >
              <ChevronLeft size={16} />
            </button>
            <span>
              {page} / {lastPage}
            </span>
            <button
              aria-label="Page suivante"
              disabled={page >= lastPage || busy}
              onClick={() => setPage(page + 1)}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      </section>
      <details className="economics-note">
        <summary>
          Comprendre la valeur de rétention
          <ChevronDown size={14} />
        </summary>
        <p>
          Scénario : probabilité de résiliation × 20 % de succès supposé × frais
          mensuels × 70 % de marge × 6 mois − 10 de coût. Les valeurs sont des
          hypothèses à examiner, pas des gains démontrés. L’export reprend les
          filtres et la recherche, dans la limite de 50 000 observations.
        </p>
      </details>
      {selected && (
        <CustomerDetail customer={selected} onClose={() => setSelected(null)} />
      )}
    </main>
  );
}
