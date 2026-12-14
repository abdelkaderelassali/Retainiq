import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  CircleAlert,
  CircleCheck,
  Cpu,
  Database,
  LoaderCircle,
  Play,
  SendHorizontal,
} from "lucide-react";
import { number, percent, request } from "../api";
import { BackButton, Notice, PageHeading } from "../components/Interface";
import { HistoryChart, ModelEvidence, PlanChart } from "../components/Charts";
import { CustomerDetail, CustomerTable } from "../components/Customers";

const SUGGESTIONS = [
  "Quels clients risquent de partir ?",
  "Quelle offre est la plus risquée et combien d’argent est en jeu ?",
  "Pourquoi le client L000000164 risque de partir et que faut-il faire ?",
];

const TOOL_LABELS = {
  resume_portefeuille: "Résumé du portefeuille",
  lister_clients: "Liste de clients",
  fiche_client: "Fiche client",
  historique_churn: "Historique du churn",
  performance_modele: "Performance du modèle",
};
const ARG_LABELS = {
  priorite: "par priorité",
  risque_max: "les plus à risque",
  risque_min: "les plus stables",
};

function toolText(call) {
  const args = call.arguments || {};
  const details = [
    args.offre,
    args.ville,
    args.identifiant,
    ARG_LABELS[args.tri],
  ].filter(Boolean);
  return `${TOOL_LABELS[call.name] || call.name}${details.length ? ` · ${details.join(" · ")}` : ""}`;
}

function Inline({ text }) {
  // Only **bold** is interpreted; everything else is plain text (no HTML injection).
  return text
    .split(/(\*\*[^*]+\*\*)/g)
    .map((part, index) =>
      part.startsWith("**") && part.endsWith("**") ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : (
        part
      ),
    );
}

function AnswerText({ text }) {
  const blocks = text.trim().split(/\n\s*\n/);
  return (
    <div className="ai-text">
      {blocks.map((block, index) => {
        const lines = block.split("\n").filter((line) => line.trim());
        const list = lines.every((line) =>
          /^\s*(?:[-•*]|\d+[.)])\s+/.test(line),
        );
        if (list)
          return (
            <ul key={index}>
              {lines.map((line, item) => (
                <li key={item}>
                  <Inline text={line.replace(/^\s*(?:[-•*]|\d+[.)])\s+/, "")} />
                </li>
              ))}
            </ul>
          );
        return (
          <p key={index}>
            <Inline text={lines.join(" ")} />
          </p>
        );
      })}
    </div>
  );
}

function AiAnswer({ result, onSelect }) {
  const unverified = result.unverified_numbers || [];
  return (
    <div className="ai-answer">
      <div className="ai-meta">
        <span className="ai-badge">
          <Cpu size={13} />
          IA locale · {result.model}
        </span>
        <span>{result.seconds} s</span>
        {unverified.length === 0 ? (
          <span className="ai-verify ok">
            <CircleCheck size={13} />
            Chiffres vérifiés dans les données
          </span>
        ) : (
          <span className="ai-verify warn">
            <CircleAlert size={13} />
            Non retrouvé dans les données : {unverified.join(", ")}
          </span>
        )}
      </div>
      <AnswerText text={result.answer} />
      {result.tools?.length > 0 && (
        <div className="ai-sources">
          <span>
            <Database size={13} />
            Données consultées
          </span>
          {result.tools.map((call, index) => (
            <code key={index}>{toolText(call)}</code>
          ))}
        </div>
      )}
      {result.rows?.length > 0 && (
        <CustomerTable rows={result.rows.slice(0, 5)} onSelect={onSelect} />
      )}
    </div>
  );
}

function RuleAnswer({ result, onSelect, navigate }) {
  const filters = result.filters || {};
  const segment = [filters.plan && `offre ${filters.plan}`, filters.region]
    .filter(Boolean)
    .join(" · ");
  if (result.kind === "retention")
    return (
      <>
        <p className="answer-summary">
          {segment ? (
            <>
              Sur {number(result.overview.summary.customers)} clients ({segment}
              ),{" "}
            </>
          ) : null}
          <strong>{number(result.overview.summary.high_risk)}</strong>{" "}
          {segment ? "présentent" : "clients présentent"} un risque élevé ·
          risque moyen {percent(result.overview.summary.mean_risk)}. Voici les
          cinq premières priorités par valeur estimée.
        </p>
        <CustomerTable rows={result.rows.slice(0, 5)} onSelect={onSelect} />
        <button className="text-button" onClick={() => navigate("/clients")}>
          Ouvrir la liste des clients
          <ArrowRight size={15} />
        </button>
      </>
    );
  if (result.kind === "safe")
    return (
      <>
        <p className="answer-summary">
          Les cinq clients au risque de résiliation le plus faible
          {segment ? ` (${segment})` : ""}. Aucune action de rétention n’est
          nécessaire pour eux.
        </p>
        <CustomerTable rows={result.rows.slice(0, 5)} onSelect={onSelect} />
      </>
    );
  if (result.kind === "customer")
    return result.rows.length ? (
      <>
        <p className="answer-summary">
          Risque de résiliation à 30 jours :{" "}
          <strong>{percent(result.rows[0].churn_probability)}</strong>. Ouvrez
          la fiche pour voir les signaux et l’action conseillée.
        </p>
        <CustomerTable rows={result.rows} onSelect={onSelect} />
      </>
    ) : (
      <p className="answer-summary">
        Aucun client publié ne porte l’identifiant{" "}
        <strong>{filters.customer_id}</strong>.
      </p>
    );
  if (result.kind === "history") return <HistoryChart rows={result.rows} />;
  if (result.kind === "model")
    return <ModelEvidence model={result.overview.model} />;
  return (
    <>
      <PlanChart
        rows={result.overview[result.kind]}
        label={
          result.kind === "regions"
            ? "Risque moyen par région"
            : "Risque moyen par offre"
        }
      />
      <button className="text-button" onClick={() => navigate("/analyses")}>
        Explorer les analyses
        <ArrowRight size={15} />
      </button>
    </>
  );
}

function Thinking({ since }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="ai-thinking" role="status">
      <LoaderCircle size={16} className="spin" />
      L’IA consulte les données… {Math.floor((now - since) / 1000)} s
    </div>
  );
}

export default function Assistant({ overview, navigate }) {
  const [question, setQuestion] = useState("");
  const [thread, setThread] = useState([]);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const [customer, setCustomer] = useState(null);
  const [status, setStatus] = useState(null);
  const input = useRef(null);
  const end = useRef(null);
  useEffect(() => {
    request("/assistant/status")
      .then(setStatus)
      .catch(() => setStatus({ online: false }));
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [thread.length, busy]);

  async function analyze(event, suggestion) {
    event?.preventDefault();
    const text = (suggestion || question).trim();
    if (text.length < 3 || busy) {
      input.current?.focus();
      return;
    }
    const history = thread.flatMap((turn) => [
      { role: "user", content: turn.question },
      ...(turn.result.answer
        ? [{ role: "assistant", content: turn.result.answer }]
        : []),
    ]);
    setQuestion("");
    setBusy({ question: text, since: Date.now() });
    setError("");
    try {
      const result = await request("/analyze", {
        method: "POST",
        body: JSON.stringify({ question: text, history }),
      });
      setThread((items) => [...items, { question: text, result }]);
    } catch (error) {
      setQuestion(text);
      setError(error.message);
    } finally {
      setBusy(null);
    }
  }

  const composer = (compact) => (
    <form
      className={`composer simplified-composer ${compact ? "followup" : ""}`}
      onSubmit={analyze}
    >
      <label htmlFor="question" className="visually-hidden">
        Votre question sur vos données clients
      </label>
      <textarea
        id="question"
        ref={input}
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        maxLength={1000}
        rows={compact ? 2 : undefined}
        placeholder={
          compact
            ? "Posez une question de suivi…"
            : "Quels clients devrions-nous contacter en priorité ?"
        }
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) analyze(event);
        }}
      />
      <div className="composer-bottom">
        <span className="composer-source">
          <span
            className={`connection-dot ${status && !status.online ? "offline" : ""}`}
          />
          {status?.online
            ? `IA locale · ${status.model}`
            : status
              ? "IA indisponible · réponses par règles"
              : "Données de rétention"}
        </span>
        <button className="run-button" type="submit" disabled={!!busy}>
          {busy ? (
            <LoaderCircle size={16} className="spin" />
          ) : compact ? (
            <SendHorizontal size={16} />
          ) : (
            <Play size={16} />
          )}{" "}
          {busy ? "Analyse en cours…" : compact ? "Envoyer" : "Analyser"}
        </button>
      </div>
    </form>
  );

  if (thread.length || busy) {
    return (
      <main className="workspace focused-page">
        <BackButton
          onClick={() => {
            if (busy) return;
            setThread([]);
            setError("");
          }}
        >
          Nouvelle conversation
        </BackButton>
        <PageHeading
          section="Assistant analytique"
          title="Analyste IA."
          description="Réponses rédigées par un modèle local à partir des données de la plateforme."
        />
        {thread.map((turn, index) => (
          <section className="thread-turn" key={index}>
            <p className="thread-question">{turn.question}</p>
            <div className="surface answer-panel">
              {turn.result.kind === "ai" ? (
                <AiAnswer result={turn.result} onSelect={setCustomer} />
              ) : (
                <>
                  {turn.result.ai_unavailable && (
                    <p className="ai-fallback">
                      <CircleAlert size={14} />
                      L’IA locale n’a pas répondu : réponse calculée par règles.
                    </p>
                  )}
                  <RuleAnswer
                    result={turn.result}
                    onSelect={setCustomer}
                    navigate={navigate}
                  />
                </>
              )}
            </div>
          </section>
        ))}
        {busy && (
          <section className="thread-turn">
            <p className="thread-question">{busy.question}</p>
            <div className="surface answer-panel">
              <Thinking since={busy.since} />
            </div>
          </section>
        )}
        <Notice error={error} />
        {composer(true)}
        <div ref={end} />
        {customer && (
          <CustomerDetail
            customer={customer}
            onClose={() => setCustomer(null)}
          />
        )}
      </main>
    );
  }
  return (
    <main className="landing">
      <div className="orb" aria-hidden="true" />
      <section className="hero">
        <div className="eyebrow">Analyste IA local</div>
        <h1>
          Anticipez le départ{" "}
          <span className="keep-together">
            de <em>vos clients</em>
          </span>
        </h1>
        <p className="hero-description">
          Posez une question en langage naturel.
          <br className="desktop-break" /> L’IA répond à partir des données
          vérifiées de la plateforme.
        </p>
        {composer(false)}
        <Notice error={error} />
        <div className="suggestions quiet-suggestions">
          {SUGGESTIONS.map((text) => (
            <button
              key={text}
              disabled={!!busy}
              onClick={(event) => analyze(event, text)}
            >
              {text}
              <ArrowRight size={12} />
            </button>
          ))}
        </div>
      </section>
      <footer className="landing-footer">
        <span>{number(overview?.summary.customers)} clients disponibles</span>
        <span className="footer-divider">·</span>
        <span>Modèle exécuté sur votre machine</span>
        <span className="footer-divider">·</span>
        <span>Données synthétiques</span>
      </footer>
    </main>
  );
}
