### Documentation globale du projet ici
On ajustera ce fichier au final, pour les détails entre nous devs, voir `description.md`

## Serveur web Cloud

Installer les dépendances Python et configurer les clés Groq/OpenRouter dans
`.env` à partir de `.env.example`, puis lancer le serveur depuis la racine :

```bash
python -m pip install -r requirements.txt
python server.py
```

Le serveur écoute uniquement sur `127.0.0.1:8765`. Son API expose
`GET /api/config` et `GET /api/models`, ainsi que `POST /api/chat`,
`POST /api/group` et `POST /api/analyze`. Les clés restent côté serveur et les
fichiers cachés, dont `.env`, ne sont pas servis comme fichiers statiques.
`GROQ_MODEL` et `OPENROUTER_DEFAULT_MODEL` sont facultatifs ; sans eux, les
modèles par défaut du client LLM sont utilisés.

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
