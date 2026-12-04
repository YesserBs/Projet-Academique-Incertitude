### Documentation globale du projet ici
On ajustera ce fichier au final, pour les détails entre nous devs, voir `description.md`

## Serveur web Cloud

Installer les dépendances Python et configurer les clés Groq/OpenRouter dans
`.env` à partir de `.env.example`, puis lancer le serveur depuis la racine :

```bash
if [ ! -f .env ]; then cp .env.example .env; fi
# Remplacer les valeurs GROQ_API_KEY et OPENROUTER_API_KEY par vos propres clés.
python -m pip install -r requirements.txt
python server.py
```

Le fichier `.env` est local et ignoré par Git : ne le poussez jamais. Si vous
n'avez pas encore de clé pour un fournisseur, laissez sa clé vide ; l'interface
indiquera qu'elle n'est pas configurée. Le serveur lit `.env` à son démarrage.

Le serveur écoute uniquement sur `127.0.0.1:8765`. Son API expose
`GET /api/config` et `GET /api/models`, ainsi que `POST /api/chat`,
`POST /api/group` et `POST /api/analyze`. Les clés restent côté serveur et les
fichiers cachés, dont `.env`, ne sont pas servis comme fichiers statiques.
`GROQ_MODEL` et `OPENROUTER_DEFAULT_MODEL` sont facultatifs ; sans eux, les
deux utilisent `openai/gpt-oss-20b`, comme dans la configuration de référence.
`LLM_TIMEOUT_SECONDS` règle le délai des fournisseurs cloud (45 secondes par
défaut). Ces paramètres cloud sont distincts des variables `OLLAMA_*` du modèle
local.

Lancer les tests du dépôt avec :

```bash
python -m pytest -q
```

## Modèle local

Le fournisseur `ollama` est disponible dans le client existant
`services/llm_client.py`, à côté de Groq et OpenRouter. Le modèle de test initial
est Qwen3 1.7B Q4_K_M et ne nécessite aucune clé API.

Avec Docker et Docker Compose installés, lancer depuis la racine du dépôt :

```bash
docker compose up -d --build
```

Le modèle est accessible sur <http://localhost:11434/v1/chat/completions>.
Le conteneur fournit le modèle ; l'appel Python passe par
`await ask_llm("Bonjour", provider="ollama")`.

Voir [description.md](./description.md#modèle-local-ollama) pour l'installation
Python, les paramètres, les tests et le changement de modèle.
