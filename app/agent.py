"""Local AI analyst for the assistant page.

A local model served by Ollama answers questions in natural language, but every
number comes from a small set of read-only tools that wrap the same bound-parameter
queries as the rest of the API. The model never writes SQL and never sees raw tables.
If Ollama is unavailable the API falls back to the rule-based assistant.
"""
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
MODEL = os.getenv("ASSISTANT_MODEL", "qwen2.5:7b")
MODE = os.getenv("ASSISTANT_MODE", "ai")  # "ai" or "rules"
TIMEOUT = float(os.getenv("ASSISTANT_TIMEOUT", "150"))  # whole answer, below the 180 s proxy limit
MAX_ROUNDS = 4
CONTEXT = int(os.getenv("ASSISTANT_CONTEXT", "4096"))
GPU_LAYERS = os.getenv("ASSISTANT_GPU_LAYERS")  # e.g. 99 to keep the whole model on the GPU

SYSTEM = """Tu es l’analyste de rétention de RetainIQ, une plateforme qui prédit la résiliation \
des abonnés (horizon 30 jours) d’un service d’abonnement au Maroc.

Règles strictes :
- Chaque chiffre de ta réponse doit venir d’un outil appelé dans cette conversation. N’invente jamais un chiffre, un client ou une tendance.
- Appelle les outils dont tu as besoin avant de répondre. Si aucun outil ne couvre la question, dis-le simplement et propose ce que tu peux analyser.
- Offres : Essential, Plus, Premium. Villes : Casablanca, Rabat, Marrakech, Tangier (Tanger).
- Montants en MAD. Risque = probabilité de résiliation dans les 30 jours. "Valeur nette" = gain estimé d’un contact de rétention moins son coût.
- Pour comparer les offres ou les villes, appelle resume_portefeuille une seule fois sans filtre : il contient les listes déjà classées du plus au moins risqué, avec le revenu à risque de chaque segment, et les champs offre_la_plus_risquee / ville_la_plus_risquee. Utilise ces classements tels quels ; ne compare pas toi-même.
- Pour recommander une action à un client, utilise uniquement actions_possibles et action_recommandee de fiche_client (Ne rien faire, Assistance facturation, Appel de support, Remise de 20 % sur 3 mois). N’invente aucune autre action, remise ou offre.
- Ne recommande jamais d’action pour un client précis sans avoir sa fiche_client dans la conversation. Pour une liste de clients, ne propose pas d’action commune : invite à demander la fiche d’un client.
- Recopie les chiffres tels que les outils les donnent (pourcentages déjà en %), sans recalculer.
- Réponds dans la langue de la question (français par défaut), en 2 à 5 phrases ou une courte liste, sans titres. Termine par une action concrète quand c’est pertinent.
- Les données sont synthétiques (projet de démonstration) : ne le répète pas à chaque réponse.
"""


def _segment_properties():
    return {
        "offre": {"type": "string", "description": "Filtre optionnel : Essential, Plus ou Premium"},
        "ville": {"type": "string", "description": "Filtre optionnel : Casablanca, Rabat, Marrakech ou Tangier"},
    }


TOOLS = [
    {"type": "function", "function": {
        "name": "resume_portefeuille",
        "description": "Chiffres clés du portefeuille (clients, risque élevé, risque moyen, revenu mensuel à risque, contacts rentables) et classements par offre et par ville, du plus au moins risqué, avec le revenu à risque de chaque segment. Filtrable par offre et/ou ville.",
        "parameters": {"type": "object", "properties": _segment_properties()}}},
    {"type": "function", "function": {
        "name": "lister_clients",
        "description": "Liste de clients. tri='priorite' : les plus rentables à contacter ; 'risque_max' : les plus à risque ; 'risque_min' : les plus stables. Filtrable par offre et/ou ville.",
        "parameters": {"type": "object", "properties": {
            **_segment_properties(),
            "tri": {"type": "string", "enum": ["priorite", "risque_max", "risque_min"]},
            "nombre": {"type": "integer", "description": "Entre 1 et 10, 5 par défaut"}}}}},
    {"type": "function", "function": {
        "name": "fiche_client",
        "description": "Fiche d’un client par identifiant (ex. L000000164) : offre, ville, abonnement, risque, valeur nette, signaux et comportement récent.",
        "parameters": {"type": "object", "properties": {"identifiant": {"type": "string"}}, "required": ["identifiant"]}}},
    {"type": "function", "function": {
        "name": "historique_churn",
        "description": "Taux de résiliation observé par mois sur l’historique (12 000 abonnés).",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "performance_modele",
        "description": "Qualité du modèle de prédiction sur les données de test : ROC AUC, PR AUC, précision et lift sur les 10 % les plus risqués, Brier, seuil de risque élevé.",
        "parameters": {"type": "object", "properties": {}}}},
]


SIGNALS = {"Failed payment: billing assistance": "échec de paiement (proposer une aide à la facturation)",
           "Declining usage: onboarding support": "usage en baisse (proposer un accompagnement)",
           "Inactive: check in": "inactivité (reprendre contact)",
           "Repeated support: review issues": "demandes de support répétées (vérifier les problèmes de service)"}


def _signals(value):
    if not value:
        return "aucun signal fort"
    return "; ".join(SIGNALS.get(part.strip(), part.strip()) for part in value.split(";") if part.strip())


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(c) != "Mn").strip()


def _pct(value):
    return round(float(value or 0) * 100, 1)


def _mad(value):
    return round(float(value or 0), 2)


class Toolbox:
    """Executes tool calls against the serving database through the API's own helpers."""

    def __init__(self, api):
        self.api = api
        options = api.query("SELECT array_agg(DISTINCT plan) AS plans, array_agg(DISTINCT region) AS regions FROM predictions")[0]
        self.plans = {_fold(p): p for p in options["plans"] or []}
        self.regions = {_fold(r): r for r in options["regions"] or []}
        self.regions.setdefault("tanger", self.regions.get("tangier", "Tangier"))
        self.rows = []
        self.calls = []

    def _params(self, args):
        params = {}
        for key, known, column in (("offre", self.plans, "plan"), ("ville", self.regions, "region")):
            value = args.get(key)
            if value in (None, "", "toutes", "all"):
                continue
            match = known.get(_fold(value))
            if not match:
                raise ValueError(f"{key} inconnue : {value}. Valeurs possibles : {', '.join(sorted(set(known.values())))}.")
            params[column] = [match]
        return params

    @staticmethod
    def _client(row):
        return {"id": row["customer_id"], "offre": row["plan"], "ville": row["region"],
                "risque_30j_pct": _pct(row["churn_probability"]), "abonnement_mad": _mad(row["monthly_fee"]),
                "valeur_nette_mad": _mad(row["retention_value"]), "signaux": _signals(row["signals"])}

    def _breakdown(self, column, where, values):
        rows = self.api.query(
            f"SELECT {column} AS name, count(*) AS clients, count(*) FILTER (WHERE risk_band='High') AS risque_eleve,"
            " avg(churn_probability) AS risque, sum(monthly_fee*churn_probability) AS revenu FROM predictions" + where +
            f" GROUP BY {column} ORDER BY avg(churn_probability) DESC", values)
        return [{"nom": r["name"], "rang_risque": rank, "clients": r["clients"], "nb_clients_risque_eleve": r["risque_eleve"],
                 "risque_moyen_pct": _pct(r["risque"]), "revenu_mensuel_a_risque_mad": _mad(r["revenu"])}
                for rank, r in enumerate(rows, start=1)]

    def resume_portefeuille(self, args):
        params = self._params(args)
        data = self.api.overview(params)
        s = data["summary"]
        where, values = self.api.filters(params)
        by_plan = self._breakdown("plan", where, values)
        by_region = self._breakdown("region", where, values)
        result = {"segment": {"offre": params.get("plan", ["toutes"])[0], "ville": params.get("region", ["toutes"])[0]},
                  "clients": s["customers"], "nb_clients_risque_eleve": s["high_risk"], "risque_moyen_pct": _pct(s["mean_risk"]),
                  "revenu_mensuel_a_risque_mad": _mad(s["fees_at_risk"]), "nb_contacts_rentables": s["actionable"],
                  "seuil_risque_eleve_pct": _pct((data.get("model") or {}).get("threshold")),
                  "par_offre_du_plus_au_moins_risque": by_plan, "par_ville_du_plus_au_moins_risque": by_region}
        if len(by_plan) > 1:
            result["offre_la_plus_risquee"] = by_plan[0]["nom"]
        if len(by_region) > 1:
            result["ville_la_plus_risquee"] = by_region[0]["nom"]
        return result

    def lister_clients(self, args):
        params = self._params(args)
        count = max(1, min(int(args.get("nombre") or 5), 10))
        order = args.get("tri") or "priorite"
        where, values = self.api.filters(params)
        orders = {"priorite": "retention_value DESC", "risque_max": "churn_probability DESC", "risque_min": "churn_probability ASC"}
        if order not in orders:
            raise ValueError("tri doit être priorite, risque_max ou risque_min.")
        rows = self.api.query("SELECT " + self.api.COLUMNS + " FROM predictions" + where +
                              " ORDER BY " + orders[order] + ", snapshot_id LIMIT %s", [*values, count])
        self.rows = rows
        return {"tri": order, "clients": [self._client(r) for r in rows]}

    def fiche_client(self, args):
        match = re.search(r"([cl])\s?0*(\d{1,9})", str(args.get("identifiant", "")), re.I)
        if not match:
            raise ValueError("Identifiant attendu au format L000000164.")
        customer = f"{match.group(1).upper()}{int(match.group(2)):09d}"
        rows = self.api.query("SELECT " + self.api.COLUMNS + ",features FROM predictions WHERE customer_id=%s", (customer,))
        if not rows:
            return {"trouve": False, "identifiant": customer}
        row = rows[0]
        self.rows = [{k: v for k, v in row.items() if k != "features"}]
        f = row["features"] or {}
        behaviour = {"sessions_30j": f.get("sessions_30d"), "jours_depuis_connexion": f.get("days_since_login"),
                     "evolution_usage_pct": _pct(f.get("usage_change")), "tickets_support_30j": f.get("support_tickets_30d"),
                     "echecs_paiement_30j": f.get("payment_failures_30d"), "anciennete_mois": f.get("tenure_months"),
                     "engagement_mois": f.get("contract_months"), "renouvellement_auto": bool(f.get("auto_renew"))}
        result = {"trouve": True, **self._client(row), "comportement": behaviour}
        try:
            uplift = self.api.decision.client(row["snapshot_id"])
            if uplift.get("options"):
                result["actions_possibles"] = [{"action": o["label"], "gain_retention_points": _pct(o["uplift"]),
                                                "cout_mad": _mad(o["cost"]), "valeur_nette_6_mois_mad": _mad(o["net_value"])}
                                               for o in uplift["options"]]
                result["action_recommandee"] = uplift["recommended"]["label"]
        except Exception:  # the uplift model is optional for this answer
            pass
        return result

    def historique_churn(self, args):
        rows = self.api.query(
            "SELECT to_char(date_trunc('month', observation_date), 'YYYY-MM') AS mois, sum(customers) AS observations,"
            " sum(observed_churn_rate*customers)/NULLIF(sum(customers),0) AS churn FROM churn_cube"
            " WHERE observed_churn_rate IS NOT NULL GROUP BY 1 ORDER BY 1")
        return {"mois": [{"mois": r["mois"], "observations": r["observations"], "churn_pct": _pct(r["churn"])} for r in rows]}

    def performance_modele(self, args):
        model = self.api.overview({}).get("model") or {}
        test = model.get("test") or {}
        if not test:
            return {"disponible": False}
        return {"algorithme": model.get("name"), "calibration": (model.get("calibration") or {}).get("method"),
                "clients_de_test": (model.get("counts") or {}).get("test"),
                "roc_auc": round(test.get("roc_auc", 0), 3), "pr_auc": round(test.get("pr_auc", 0), 3),
                "taux_de_churn_reel_pct": _pct(test.get("prevalence")),
                "precision_top10_pct": _pct(test.get("precision_at_10pct")), "lift_top10": round(test.get("lift_at_10pct", 0), 2),
                "brier": round(test.get("brier", 0), 4), "brier_reference_sans_modele": round(model.get("baseline_brier") or 0, 4),
                "seuil_risque_eleve_pct": _pct(model.get("threshold"))}

    def run(self, name, args):
        if name not in {tool["function"]["name"] for tool in TOOLS}:
            return {"erreur": f"Outil inconnu : {name}"}
        try:
            result = getattr(self, name)(args if isinstance(args, dict) else {})
        except (ValueError, TypeError) as error:
            result = {"erreur": str(error)}
        self.calls.append({"name": name, "arguments": args})
        return result


REFERENCE = re.compile(r"\b(cette|cet|ce|ces|celle|celui|ceux|eux|la meme|le meme|meme offre|meme ville|ici|la-bas|premier|premiere|deuxieme|second|seconde|troisieme|quatrieme|cinquieme|dernier|derniere)\b")
ORDINALS = {"premier": 0, "premiere": 0, "deuxieme": 1, "second": 1, "seconde": 1, "troisieme": 2,
            "quatrieme": 3, "cinquieme": 4, "dernier": -1, "derniere": -1}


def resolve_references(question, history, plans, regions):
    """For follow-ups like "et dans cette offre ?", carry over the plan/city/customer of the previous turn."""
    text = _fold(question)
    if not history or not REFERENCE.search(text):
        return question
    previous = " ".join(item["content"] for item in history[-2:])
    words = set(re.findall(r"[a-z0-9]+", _fold(previous)))
    extra = [p for p in plans if _fold(p) in words and _fold(p) != "plus" and _fold(p) not in text]
    extra += [r for r in regions if _fold(r) in words and _fold(r) not in text]
    ids = list(dict.fromkeys(re.findall(r"\b[CL]\d{9}\b", history[-1]["content"] if history[-1]["role"] == "assistant" else previous)))
    ordinal = next((ORDINALS[w] for w in re.findall(r"[a-z]+", text) if w in ORDINALS), None)
    if not re.search(r"\b[cl]\s?\d", text) and ids:
        if ordinal is not None and (ordinal < len(ids)):
            extra = [ids[ordinal]]
        elif "client" in text and len(ids) == 1 and not re.search(r"\bclients\b", text):
            extra.append(ids[0])
    return question + (" (" + " ".join(extra[:3]) + ")" if extra else "")


def prefetch(api, question, history=None):
    """Use the deterministic question parser to choose the first tool calls, so the model starts from verified data."""
    try:
        options = api.query("SELECT array_agg(DISTINCT plan) AS plans,array_agg(DISTINCT region) AS regions FROM predictions")[0]
        question = resolve_references(question, history, options["plans"] or (), options["regions"] or ())
        kind, found = api.understand(question, options["plans"] or (), options["regions"] or ())
    except ValueError:
        return []
    segment = {}
    if found.get("plan"):
        segment["offre"] = found["plan"]
    if found.get("region"):
        segment["ville"] = found["region"]
    return {
        "retention": [("resume_portefeuille", segment), ("lister_clients", {**segment, "tri": "priorite", "nombre": 5})],
        "safe": [("lister_clients", {**segment, "tri": "risque_min", "nombre": 5})],
        "plans": [("resume_portefeuille", {})],
        "regions": [("resume_portefeuille", {})],
        "customer": [("fiche_client", {"identifiant": found.get("customer_id", "")})],
        "history": [("historique_churn", {})],
        "model": [("performance_modele", {})],
    }.get(kind, [])


def _chat(messages, timeout):
    body = {"model": MODEL, "messages": messages, "tools": TOOLS, "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0.1, "num_ctx": CONTEXT, **({"num_gpu": int(GPU_LAYERS)} if GPU_LAYERS else {})}}
    request = urllib.request.Request(OLLAMA_URL + "/api/chat", data=json.dumps(body, default=str).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)["message"]


def _history(history):
    clean = []
    for item in (history or [])[-4:]:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            clean.append({"role": item["role"], "content": item["content"][:1000]})
    return clean


NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,](\d+))?")


def _numbers(value, out):
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        out.append(float(value))
    elif isinstance(value, dict):
        for item in value.values():
            _numbers(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _numbers(item, out)
    elif isinstance(value, str):
        for whole, decimals in NUMBER.findall(value):
            out.append(float(re.sub(r"\D", "", whole) + ("." + decimals if decimals else "")))


def check_numbers(text, evidence, question=""):
    """Every number in the answer must match a tool result (or the question). Returns the unverified ones."""
    known = []
    _numbers(evidence, known)
    _numbers(question, known)
    known += [30, 10, 20, 3, 6, 12, 100]  # horizon, top 10 %, action labels, 12-month history, percent
    cleaned = re.sub(r"\b[CL]\d{9}\b", " ", text)                 # customer ids
    cleaned = re.sub(r"(?m)^\s*\d+[.)]\s", " ", cleaned)           # list numbering
    unverified = []
    for whole, decimals in NUMBER.findall(cleaned):
        value = float(re.sub(r"\D", "", whole) + ("." + decimals if decimals else ""))
        if 2000 <= value <= 2100 and not decimals:
            continue  # years
        if not any(abs(value - k) <= max(0.051, abs(k) * 0.005) for k in known):
            unverified.append((whole + ("," + decimals if decimals else "")).replace("\u202f", " "))
    return unverified


class Unavailable(Exception):
    pass


def answer(api, question, history=None):
    if MODE != "ai":
        raise Unavailable("mode règles")
    tools = Toolbox(api)
    evidence = []
    messages = [{"role": "system", "content": SYSTEM}, *_history(history), {"role": "user", "content": question}]
    started = time.monotonic()
    planned = prefetch(api, question, _history(history))
    if planned:
        calls = [{"function": {"name": name, "arguments": args}} for name, args in planned]
        messages.append({"role": "assistant", "content": "", "tool_calls": calls})
        for name, args in planned:
            result = tools.run(name, args)
            evidence.append(result)
            messages.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False, default=str)})
    try:
        for _ in range(MAX_ROUNDS):
            remaining = TIMEOUT - (time.monotonic() - started)
            if remaining < 5:
                raise Unavailable("délai dépassé")
            message = _chat(messages, remaining)
            calls = message.get("tool_calls") or []
            if not calls:
                text = (message.get("content") or "").strip()
                if not text:
                    raise Unavailable("réponse vide")
                return {"kind": "ai", "answer": text, "model": MODEL, "tools": tools.calls, "rows": tools.rows,
                        "unverified_numbers": check_numbers(text, evidence, question + " " + " ".join(m["content"] for m in _history(history))),
                        "seconds": round(time.monotonic() - started, 1)}
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
            for call in calls:
                function = call.get("function", {})
                arguments = function.get("arguments") or {}
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except json.JSONDecodeError:
                        arguments = {}
                result = tools.run(function.get("name", ""), arguments)
                evidence.append(result)
                messages.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False, default=str)})
        raise Unavailable("trop d’appels d’outils")
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, KeyError, json.JSONDecodeError) as error:
        raise Unavailable(str(error)) from error


def status():
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=3) as response:
            models = [m["name"] for m in json.load(response).get("models", [])]
        return {"mode": MODE, "model": MODEL, "online": MODE == "ai" and MODEL in models}
    except (urllib.error.URLError, OSError, ValueError):
        return {"mode": MODE, "model": MODEL, "online": False}
