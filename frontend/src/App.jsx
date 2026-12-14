import { Megaphone } from "lucide-react";
import { lazy, Suspense, useEffect, useState, useRef } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  ChevronRight,
  Database,
  LayoutDashboard,
  Menu,
  RefreshCw,
  ShieldCheck,
  MessageSquareText,
  Target,
  UsersRound,
  X,
} from "lucide-react";
import { request } from "./api";
import { Loading, Notice } from "./components/Interface";

const Overview = lazy(() => import("./pages/Overview"));
const Clients = lazy(() => import("./pages/Clients"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Data = lazy(() => import("./pages/Data"));
const Model = lazy(() => import("./pages/Model"));
const System = lazy(() => import("./pages/System"));
const Assistant = lazy(() => import("./pages/Assistant"));
const Campaigns = lazy(() => import("./pages/Campaigns"));
const Decision = lazy(() => import("./pages/Decision"));
const TITLES = {
  "/decisions": "Centre de décision",
  "/campagnes": "Campagne pilote",
  "/": "Vue d’ensemble",
  "/clients": "Clients",
  "/analyses": "Analyses du churn",
  "/donnees": "Sources de données",
  "/modele": "Évaluation du modèle",
  "/systeme": "État de la plateforme",
  "/assistant": "Assistant analytique",
};
const GROUPS = [
  [
    "Pilotage",
    [
      ["/", "Vue d’ensemble", LayoutDashboard],
      ["/clients", "Clients", UsersRound],
      ["/decisions", "Centre de décision", Target],
      ["/campagnes", "Campagne pilote", Megaphone],
      ["/analyses", "Analyses du churn", BarChart3],
    ],
  ],
  [
    "Plateforme",
    [
      ["/donnees", "Sources de données", Database],
      ["/modele", "Modèle prédictif", Target],
      ["/systeme", "Infrastructure", Activity],
    ],
  ],
];

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [overview, setOverview] = useState(null);
  const [online, setOnline] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => {
    if (!menuOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, [menuOpen]);
  const failures = useRef(0);
  async function refresh() {
    setRefreshing(true);
    try {
      const data = await request("/overview");
      setOverview(data);
      failures.current = 0;
      setOnline(true);
      setError("");
    } catch {
      // One slow answer (e.g. the PC is short of memory) is not an outage:
      // retry after 5 s and only report "Hors ligne" after two failures in a row.
      failures.current += 1;
      if (failures.current === 1) {
        setTimeout(refresh, 5000);
      } else {
        setOnline(false);
        setError(
          "La connexion aux données est interrompue. Les dernières informations restent affichées.",
        );
      }
    } finally {
      setRefreshing(false);
    }
  }
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    setMenuOpen(false);
    window.scrollTo(0, 0);
  }, [location.pathname]);
  useEffect(() => {
    const handler = (event) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);
  const currentPath = location.pathname.replace(/\/$/, "") || "/";
  const title = TITLES[currentPath] || "Page introuvable";
  return (
    <div className="application-shell">
      {menuOpen && (
        <button
          className="sidebar-overlay"
          aria-label="Fermer le menu"
          onClick={() => setMenuOpen(false)}
        />
      )}
      <aside
        className={`app-sidebar ${menuOpen ? "is-open" : ""}`}
        aria-label="Barre latérale"
      >
        <Link className="sidebar-brand" to="/">
          <img className="logo-mark" src="/logo.svg" alt="" width="32" height="32" />
          <div>
            Retain<span>IQ</span>
            <small>Pilotage de la rétention</small>
          </div>
        </Link>
        <button
          className="mobile-sidebar-close"
          aria-label="Fermer la navigation"
          onClick={() => setMenuOpen(false)}
        >
          <X size={20} />
        </button>
        <nav aria-label="Navigation principale">
          {GROUPS.map(([group, links]) => (
            <div className="nav-group" key={group}>
              <span className="nav-group-label">{group}</span>
              {links.map(([path, label, Icon]) => (
                <NavLink
                  end={path === "/"}
                  key={path}
                  to={path}
                  className={({ isActive }) =>
                    `sidebar-link ${isActive ? "active" : ""}`
                  }
                >
                  <Icon size={18} />
                  <span>{label}</span>
                  {path === "/clients" && overview && (
                    <small>{overview.summary.customers}</small>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <NavLink
            to="/assistant"
            className={({ isActive }) =>
              `assistant-shortcut ${isActive ? "active" : ""}`
            }
          >
            <MessageSquareText size={17} />
            <span>Assistant analytique</span>
            <ArrowRight size={14} />
          </NavLink>
          <div className="demo-environment">
            <ShieldCheck size={15} />
            <div>
              <strong>Environnement démo</strong>
              <span>Données synthétiques</span>
            </div>
          </div>
          <span className="workspace-version">Version 6 · décembre 2026</span>
        </div>
      </aside>
      <div className="app-frame">
        <header className="app-topbar">
          <div className="topbar-location">
            <button
              className="mobile-menu-button"
              aria-label="Ouvrir la navigation"
              onClick={() => setMenuOpen(true)}
            >
              <Menu size={20} />
            </button>
            <span className="breadcrumb-parent">Espace rétention</span>
            <ChevronRight size={13} />
            <strong>{title}</strong>
          </div>
          <div className="topbar-actions">
            <span
              className={`app-connection ${online === false ? "offline" : ""}`}
              role="status"
            >
              <i />
              {online === null
                ? "Connexion…"
                : online
                  ? "Données connectées"
                  : "Hors ligne"}
            </span>
            <button
              className="topbar-refresh"
              aria-label="Actualiser les données"
              disabled={refreshing}
              onClick={refresh}
            >
              <RefreshCw size={15} className={refreshing ? "spin" : ""} />
            </button>
            <span className="demo-avatar" title="Démonstration">
              D
            </span>
          </div>
        </header>
        <div className="app-content">
          <Notice error={error} />
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/" element={<Overview overview={overview} />} />
              <Route
                path="/clients"
                element={<Clients key={location.search} overview={overview} />}
              />
              <Route
                path="/analyses"
                element={<Analytics overview={overview} />}
              />
              <Route
                path="/donnees"
                element={<Data overview={overview} online={online} />}
              />
              <Route path="/modele" element={<Model overview={overview} />} />
              <Route path="/systeme" element={<System />} />
              <Route
                path="/assistant"
                element={<Assistant overview={overview} navigate={navigate} />}
              />
              <Route
                path="*"
                element={
                  <main className="workspace">
                    <span className="eyebrow">404</span>
                    <h1>Page introuvable</h1>
                    <p>Cette page n’existe pas dans votre espace.</p>
                    <Link className="primary-button" to="/">
                      Retour à la vue d’ensemble
                    </Link>
                  </main>
                }
              />
              <Route path="/campagnes" element={<Campaigns />} />
              <Route path="/decisions" element={<Decision />} />
            </Routes>
          </Suspense>
        </div>
        <footer className="app-footer">
          <span>RetainIQ · Projet Processus décisionnel Big Data</span>
          <span>Prédictions à 30 jours · Données de démonstration</span>
        </footer>
      </div>
    </div>
  );
}
