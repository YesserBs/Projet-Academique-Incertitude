#_____________________________Bibliothèques__________________________________
import json
import logging
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

import scoring
from providers import PROVIDERS  # Islem : name, key_env, model_env, test_url par fournisseur
#_________________________________________________________________
load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

PORT = int(os.getenv("PORT", "8765"))
TIMEOUT = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
DEFAULT_MODEL = "openai/gpt-oss-20b"
MAX_BODY = 1_000_000  # 1 Mo
MAX_ANSWERS = 10  # N autorisé : 3, 5, 7 ou 10
ALLOWED_N = (3, 5, 7, 10)  # nombres d'appels autorisés pour une série
ALLOWED_INTERVALS = (1, 2, 4, 6)  # pauses autorisées entre deux appels (secondes)


#______________________________________________________________________

class ApiError(Exception):
    """Rôle : erreur "prévue" (404, 400, 501...) que les routes lèvent avec raise.
    Le serveur l'attrape et renvoie au client {"error": message} avec le bon code HTTP."""

    def __init__(self, status, message):
        """Rôle : mémorise le code HTTP (status) et le message lisible à renvoyer."""
        super().__init__(message)
        self.status = status
        self.message = message


#_______________ /api/config______________________________________

def provider_info(pid):
    """Rôle : décrit un fournisseur (nom, modèle, clé présente ou non) sans appel réseau.
    Ne contient JAMAIS la clé. Statut : not_tested ou missing_key."""
    p = PROVIDERS[pid]
    has_key = bool(os.getenv(p["key_env"], "").strip())
    return {
        "id": pid,
        "name": p["name"],
        "model": os.getenv(p["model_env"], DEFAULT_MODEL),
        "configured": has_key,
        "status": "not_tested" if has_key else "missing_key",
        "message": "Non testé" if has_key else "Clé manquante dans le .env",
    }

#_________________________________________________________________________
def test_provider(pid):
    """Rôle : teste vraiment la clé d'un fournisseur avec un appel HTTP (httpx).
    Statuts : connected | invalid_key | missing_key | error (délai, réseau, réponse inattendue)."""
    info = provider_info(pid)
    if not info["configured"]:
        return info
    key = os.getenv(PROVIDERS[pid]["key_env"]).strip()
    try:
        r = httpx.get(
            PROVIDERS[pid]["test_url"],
            headers={"Authorization": f"Bearer {key}"},
            timeout=TIMEOUT,
        )
        if r.status_code == 200:
            info.update(status="connected", message="Connecté")
        elif r.status_code in (401, 403):
            info.update(status="invalid_key", message="Clé refusée par le fournisseur")
        else:
            info.update(status="error", message=f"Réponse inattendue ({r.status_code})")
    except httpx.TimeoutException:
        info.update(status="error", message=f"Délai dépassé ({int(TIMEOUT)} s)")
    except httpx.HTTPError:
        info.update(status="error", message="Réseau indisponible")
    return info

#______________________________________________________________________________
def route_config(body):
    """Rôle : GET /api/config. Liste les fournisseurs et leur état, instantané (aucun appel réseau)."""
    return 200, {"providers": [provider_info(p) for p in PROVIDERS]}


def route_config_test(body):
    """Rôle : GET /api/config/test. Teste la connexion de chaque fournisseur (badge NON TESTÉ -> CONNECTÉ)."""
    return 200, {"providers": [test_provider(p) for p in PROVIDERS]}


#_______________ Boucle séquentielle______________________________________

def validate_sequence_params(n, interval):
    """Rôle : vérifie le nombre d'appels N (3, 5, 7 ou 10) et l'intervalle (1, 2, 4 ou 6 s).
    Lève ApiError 400 sinon, avant tout appel au fournisseur."""
    if isinstance(n, bool) or not isinstance(n, int) or n not in ALLOWED_N:
        raise ApiError(400, f"« n » doit valoir {', '.join(map(str, ALLOWED_N))}")
    if isinstance(interval, bool) or not isinstance(interval, int) or interval not in ALLOWED_INTERVALS:
        raise ApiError(400, f"« interval » doit valoir {', '.join(map(str, ALLOWED_INTERVALS))} (secondes)")


def run_sequence(ask, question, n, interval, sleep=time.sleep):
    """Rôle : pose la même question n fois, UNE APRÈS L'AUTRE (jamais en parallèle).
    - ask(question) : fonction qui fait un appel et renvoie le texte de la réponse (client d'Islem).
    - pause de `interval` secondes entre deux appels, pas après le dernier.
    - au premier échec : on s'arrête et on garde les réponses déjà reçues.
    - sleep : injectable pour tester sans attendre.
    Renvoie {"answers", "requested", "status" (complet|partiel), "error" (None ou message)},
    à passer tel quel à /api/analyze (answers + requested)."""
    answers = []
    error = None
    for i in range(n):
        if i > 0:
            sleep(interval)  # pause entre deux appels seulement
        try:
            answers.append(ask(question))
        except Exception as e:
            logging.exception("Appel %d/%d échoué", i + 1, n)  # trace dans les logs seulement
            error = e.message if isinstance(e, ApiError) else "Appel au modèle échoué"
            break  # arrêt au 1er échec, les réponses déjà reçues sont conservées
    return {
        "answers": answers,
        "requested": n,
        "status": "complet" if len(answers) == n else "partiel",
        "error": error,
    }


#_______________ /api/analyze______________________________________

def ask_groq(prompt):
    """Rôle : envoie un prompt à Groq via le client d'Islem et renvoie le texte de la réponse.
    Seul point de contact avec providers.py : à adapter à sa fonction."""
    import providers
    return providers.ask_groq(prompt)


def ai_opinion(question, answers):
    """Rôle : demande à Groq une "vérification IA" (taille estimée du groupe majoritaire
    + lecture en 3 phrases), vérifie que sa réponse JSON est valide et calcule le pourcentage.
    Si Groq échoue ou répond n'importe quoi : renvoie 'avis indisponible', le score local reste affiché."""
    numbered = "\n".join(f"Réponse {i}: {a}" for i, a in enumerate(answers, 1))
    prompt = (
        "Voici plusieurs réponses d'un modèle à la même question"
        + (f" (« {question} »)" if question else "")
        + ".\n" + numbered + "\n\n"
        "Réponds UNIQUEMENT par un objet JSON avec deux clés :\n"
        '- "majority" : nombre entier de réponses du plus grand groupe disant la même chose ;\n'
        '- "summary" : 3 phrases en français (la même chose est-elle dite ? '
        "y a-t-il une incohérence ? pourquoi ce groupe est majoritaire)."
    )
    try:
        raw = ask_groq(prompt).strip()
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        majority = int(data["majority"])
        text = str(data["summary"]).strip()
        if not 1 <= majority <= len(answers) or not text:
            raise ValueError("réponse de l'IA incohérente")
    except Exception:
        logging.exception("Avis IA indisponible")  # trace dans les logs seulement
        return {"available": False, "message": "Avis indisponible"}
    return {
        "available": True,
        "label": "estimation IA",
        "score": round(majority / len(answers) * 100, 1),
        "majority": majority,
        "total": len(answers),
        "text": text,
    }


def route_analyze(body):
    """Rôle : POST /api/analyze. Valide l'entrée (400 / 503), regroupe les réponses (grouping.py),
    calcule le score local (scoring.py) et ajoute l'avis de Groq.
    Entrée : {"question": str, "answers": [str, ...], "requested": int (option)}."""
    answers = body.get("answers")
    if not isinstance(answers, list) or not all(isinstance(a, str) for a in answers):
        raise ApiError(400, "« answers » doit être une liste de textes")
    if len(answers) > MAX_ANSWERS:
        raise ApiError(400, f"Au plus {MAX_ANSWERS} réponses")
    requested = body.get("requested", len(answers))
    if isinstance(requested, bool) or not isinstance(requested, int) or requested < len(answers):
        raise ApiError(400, "« requested » doit être un entier >= nombre de réponses")
    if len(answers) < scoring.MIN_ANSWERS:
        raise ApiError(503, "Données insuffisantes")
    question = str(body.get("question", "")).strip()

    try:
        import grouping  # Islem
    except ImportError:
        raise ApiError(501, "Regroupement indisponible (grouping.py manquant)")
    groups = grouping.group_answers(answers)  # Islem : à adapter à sa fonction
    local = scoring.coherence_score(groups, requested)
    return 200, {"groups": groups, "local": local, "ai": ai_opinion(question, answers)}


# ________________________ Routes à brancher________________________

def route_models(body):
    """Rôle : GET /api/models (catalogue OpenRouter). À implémenter par Islem, 501 en attendant."""
    # Islem : GET /api/models (catalogue OpenRouter)
    raise ApiError(501, "Route /api/models pas encore implémentée")


def route_chat(body):
    """Rôle : POST /api/chat (une question, un appel). À implémenter par Islem, 501 en attendant."""
    # Islem : POST /api/chat (validation + 1 appel par requête, via providers.py)
    raise ApiError(501, "Route /api/chat pas encore implémentée")


ROUTES = {
    ("GET", "/api/config"): route_config,
    ("GET", "/api/config/test"): route_config_test,
    ("GET", "/api/models"): route_models,
    ("POST", "/api/chat"): route_chat,
    ("POST", "/api/analyze"): route_analyze,
}


# ____________________ Serveur_____________________________

class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        """Rôle : envoie une réponse JSON (UTF-8) avec le code HTTP et l'en-tête CORS."""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self):
        """Rôle : lit le corps d'une requête POST et le décode en dictionnaire.
        Erreurs : 413 si trop gros, 400 si ce n'est pas un objet JSON valide."""
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        if length > MAX_BODY:
            raise ApiError(413, "Requête trop volumineuse")
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ApiError(400, "Corps de requête : JSON invalide")
        if not isinstance(body, dict):
            raise ApiError(400, "Corps de requête : un objet JSON est attendu")
        return body

    def handle_request(self, method):
        """Rôle : aiguillage central. Cherche la route (méthode + chemin) dans ROUTES,
        appelle sa fonction et renvoie le JSON. 404 si inconnue, 405 si mauvaise méthode,
        500 générique en cas de bug (la trace va dans les logs, jamais au client)."""
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            handler = ROUTES.get((method, path))
            if handler is None:
                if any(p == path for (_, p) in ROUTES):
                    raise ApiError(405, "Méthode non autorisée")
                raise ApiError(404, "Route inconnue")
            body = self.read_json_body() if method == "POST" else {}
            status, data = handler(body)
            self.send_json(data, status)
        except ApiError as e:
            self.send_json({"error": e.message}, e.status)
        except Exception:
            logging.exception("Erreur interne")  # trace dans les logs seulement
            self.send_json({"error": "Erreur interne du serveur"}, 500)

    def do_GET(self):
        """Rôle : appelé par http.server pour chaque requête GET."""
        self.handle_request("GET")

    def do_POST(self):
        """Rôle : appelé par http.server pour chaque requête POST."""
        self.handle_request("POST")

    def do_OPTIONS(self):
        """Rôle : répond au pré-vol CORS du navigateur (front ouvert depuis un autre port)."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, fmt, *args):
        """Rôle : écrit les requêtes reçues dans les logs avec le module logging."""
        logging.info("%s %s", self.address_string(), fmt % args)


if __name__ == "__main__":
    print(f"Serveur sur http://localhost:{PORT}")
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
