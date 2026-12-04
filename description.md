Sur VS Code, faire `Ctrl+Shift+ V` pour visualiser le Markdown.



## Les grandes étapes :

- Apprendre à utiliser un minimum Git (les bases, add, commit, push, créer une branche, pull 
le travail des camarades régulièrement, fetch)
- Une nouvelle fonctionnalité ? -> Une nouvelle branche (mais généralement on ne devrait pas avoir plus que 3 ou 4 branches)
- Avancer ensemble pas à pas, si on bloque, on pose nos questions sur le groupe Whatsapp

## Les commandes Git utiles :

- Récupérer les données du repo distant pour etre synchronisés
`git fetch`
- Sauvegarder nos changements en local :
`git add .`
`git commit -m "ton_message"`
- Récuperer le contenu du répo distant (ce qui a été déjà push)
`git pull`
- Voir les différences (modifications) :
`git diff` 
- Voir et switch les branches :
`git branch -a` switch de branche : `git switch nom-branche` créer une branche et basculer dessus : `git switch -c nom-branche`
- Après modificiations et dsauvegarde en local : on push
`git push -u origin la-branche`

le .env est le fichier qui va contenir les clés API (secretes) de chaqu'un, il ne doit jamais etre push sur le répo, il est donc ignoré grace à .gitignore, mais le .env.example nous permet de voir la structure du fichier .env qu'on devrait respecter.

## Choix provisoire du regroupement

Le regroupement actuel compare des ensembles de mots normalisés avec Jaccard
(Dice est disponible en option), puis forme les composantes connexes des paires
qui dépassent le seuil. Deux réponses sans mot significatif ne sont pas
considérées similaires : l'absence d'éléments comparables ne constitue pas une
preuve d'accord.

Le POC utilise TF-IDF et cosinus, mais compare chaque réponse au premier membre
de chaque groupe. Ce choix peut rendre le résultat dépendant de l'ordre des
réponses et ne suffit pas à établir une similarité sémantique. On conserve donc
pour l'instant le regroupement existant, plus simple à expliquer et testé, sans
présenter son score lexical comme une mesure de vérité ou de compréhension.
Avant de choisir définitivement une métrique ou un seuil, il faudra les évaluer
sur un jeu représentatif de questions et de réponses annotées.

## Serveur web Cloud

Le serveur `server.py` expose les routes utilisées par l'interface du POC :

- `GET /api/config` indique si les clés Groq et OpenRouter sont configurées et
  renvoie les modèles sélectionnés ;
- `GET /api/models` charge le catalogue OpenRouter et écarte les modèles
  d'embedding ;
- `POST /api/chat` envoie une question au fournisseur cloud choisi ;
- `POST /api/group` regroupe jusqu'à dix réponses et retourne les indices des
  réponses, la taille du groupe majoritaire et son pourcentage ;
- `POST /api/analyze` demande à Groq un commentaire indépendant sur les réponses.

Les appels de génération réutilisent `services/llm_client.py`. Le serveur est
limité à `127.0.0.1`, n'expose que Groq et OpenRouter dans cette API et ne sert
pas les fichiers cachés comme `.env`. Les tests d'API utilisent des fournisseurs
simulés ; ils ne nécessitent ni clé réelle, ni Docker, ni modèle local.
Les modèles cloud par défaut sont `openai/gpt-oss-20b` pour Groq et OpenRouter ;
`GROQ_MODEL` et `OPENROUTER_DEFAULT_MODEL` peuvent les remplacer. Le délai cloud
est réglé par `LLM_TIMEOUT_SECONDS` (45 secondes par défaut). Ces paramètres ne
modifient pas le délai ni le modèle configurés par `OLLAMA_*`.

## Modèle local Ollama

L'intégration utilise le client asynchrone existant `services/llm_client.py` et
son registre `PROVIDERS`. Le fournisseur `ollama` utilise le même endpoint
compatible OpenAI et le même format de réponse que Groq et OpenRouter. Les
erreurs continuent à être remontées sous forme de `LLMProviderError`.

### Démarrer le modèle

Prérequis : Docker avec Docker Compose v2 ou supérieur. Sur Windows et macOS,
Docker Desktop peut fournir les deux. Depuis la racine du dépôt :

```bash
docker compose up -d --build
docker compose ps
```

Cette commande démarre uniquement le service du modèle. La construction initiale
télécharge le moteur Ollama et environ 1,4 Go de poids Qwen3 ; prévoir plusieurs
Go d'espace disque pour les images et les caches Docker. Les poids sont inclus
dans l'image, sans volume qui les masque. Les constructions suivantes utilisent
le cache de téléchargement. Après la construction, les générations locales ne
nécessitent pas de connexion Internet ni de clé API.

Le profil utilise le CPU, sans GPU obligatoire. Le temps de génération et la
mémoire nécessaire dépendent du matériel et de la mémoire attribuée à Docker.
Le port est publié uniquement sur `127.0.0.1`, avec un contrôle de disponibilité
du modèle dans Compose.

```bash
docker compose logs -f ollama
docker compose exec ollama ollama list
docker compose stop
```

Si le port 11434 est déjà occupé, arrêter le service qui l'utilise ou modifier à
la fois `OLLAMA_PORT` et le port dans `OLLAMA_BASE_URL`.

### Utiliser le client Python du projet

Créer un environnement Python 3.10 ou supérieur et installer les dépendances
existantes du dépôt :

```bash
python -m venv .venv
```

Activer cet environnement : `source .venv/bin/activate` sous Linux/macOS, ou
`.\.venv\Scripts\Activate.ps1` sous PowerShell. Puis :

```bash
python -m pip install -r requirements.txt
```

Exemple Python, à exécuter depuis la racine du dépôt :

```python
import asyncio
from services.llm_client import ask_llm


async def main():
    question = "Pourquoi le ciel est-il bleu ? Réponds en deux phrases."
    for index in range(5):
        answer = await ask_llm(question, provider="ollama", seed=42 + index)
        print(f"Réponse {index + 1} : {answer}")


asyncio.run(main())
```

Chaque appel reconstruit les messages à partir du prompt et du `system_prompt`
facultatif, sans conserver l'historique des réponses précédentes. Les graines
différentes permettent de répéter la même série d'expériences sans fixer une
seule sortie pour tous les appels. Des différences entre matériels et moteurs
restent possibles. La cohérence des réponses ne garantit pas leur exactitude.

Le client propose les paramètres facultatifs `temperature`, `top_p`,
`max_tokens`, `seed` et `reasoning_effort`. Les valeurs par défaut d'Ollama sont
`temperature=0.7`, `top_p=0.9`, `max_tokens=256` et un délai de 180 secondes.
`reasoning_effort="none"` désactive le raisonnement séparé de Qwen3 pour analyser
les réponses finales. Vérifier les capacités de ce paramètre avec un autre
modèle. Une réponse peut être coupée à la limite des tokens.

Les paramètres et le délai peuvent être remplacés lors d'un appel :

```python
answer = await ask_llm(
    "Quelle est la capitale de la France ?",
    provider="ollama",
    temperature=0.7,
    max_tokens=128,
    seed=42,
    timeout_seconds=240,
)
```

Les appels cloud sans ces nouveaux paramètres conservent leur format et leur
délai existants de 45 secondes. Aucun appel vers Groq ou OpenRouter n'est ajouté
lorsque le fournisseur choisi est `ollama`.

### Configuration et changement de modèle

Les valeurs par défaut permettent de lancer Ollama sans `.env`. Pour les
personnaliser, copier `.env.example` vers `.env` : `cp .env.example .env` sous
Linux/macOS, ou `Copy-Item .env.example .env` sous PowerShell.

| Variable | Rôle |
| --- | --- |
| `OLLAMA_MODEL` | Nom partagé entre le build Docker et le modèle par défaut du client. |
| `OLLAMA_MODEL_DIGEST` | SHA-256 complet du manifeste attendu, vérifié pendant le build. |
| `OLLAMA_BASE_URL` | URL complète de chat, incluant `/v1/chat/completions`. |
| `OLLAMA_PORT` | Port exposé sur l'ordinateur, 11434 par défaut. |
| `OLLAMA_CONTEXT_LENGTH` | Contexte par défaut du serveur Ollama, 4096 tokens. |

Pour Python exécuté sur l'ordinateur, utiliser
`http://localhost:11434/v1/chat/completions`. Si un service Python est ajouté au
même réseau Compose, son URL sera `http://ollama:11434/v1/chat/completions`.
`localhost` dans un conteneur désigne ce conteneur lui-même.

Pour essayer un autre modèle, modifier `OLLAMA_MODEL` et
`OLLAMA_MODEL_DIGEST`, puis relancer `docker compose up -d --build`. Par exemple,
`qwen3:4b-q4_K_M` ou `phi4-mini` utilisent la même interface `ask_llm`.
Redémarrer aussi le processus Python s'il était déjà lancé, pour relire `.env`.
Le paramètre `model=` permet aussi de sélectionner un modèle déjà installé ;
il ne télécharge pas de nouveaux poids. Les paramètres propres au modèle peuvent
nécessiter un ajustement, mais aucun nouveau fournisseur n'est nécessaire.

Exemple pour obtenir le digest du manifeste `phi4-mini` :

```bash
python -c "import hashlib, urllib.request; data = urllib.request.urlopen('https://registry.ollama.ai/v2/library/phi4-mini/manifests/latest').read(); print('sha256:' + hashlib.sha256(data).hexdigest())"
```

Ne pas conserver le digest Qwen3 lors d'un changement de modèle : le build doit
échouer si le manifeste téléchargé ne correspond pas au digest attendu.
`OLLAMA_MODEL_DIGEST=` peut temporairement désactiver cette vérification pour
une exploration, avant de figer les poids retenus.

Le moteur Ollama est fixé à la version `0.40.19` et au digest de son image
multiarchitecture dans `docker/ollama.Dockerfile`. La publication éventuelle
d'une image préconstruite sur GHCR reste une étape ultérieure. Les poids et les
clés API ne doivent pas être ajoutés au dépôt Git.

### Tests

Depuis la racine du dépôt, avec l'environnement Python activé :

```bash
python -m pytest -q
```

Les nouveaux tests sont ajoutés à `services/test_llm_client.py`, avec les mêmes
outils `pytest`, `pytest-asyncio` et `respx` que les tests cloud. Ils simulent les
réponses HTTP pour vérifier la configuration, les appels indépendants, les
paramètres et les erreurs, sans Docker ni modèle téléchargé. L'exemple Python
ci-dessus permet de vérifier ensuite de vraies générations dans Docker.

Références : [Qwen3 1.7B Q4_K_M](https://ollama.com/library/qwen3:1.7b-q4_K_M),
[API compatible OpenAI d'Ollama](https://docs.ollama.com/api/openai-compatibility).

