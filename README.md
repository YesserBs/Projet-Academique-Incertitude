### Documentation globale du projet ici
On ajustera ce fichier au final, pour les détails entre nous devs, voir `description.md`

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
