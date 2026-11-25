# Partie IA — Incertitude LLM

Module en charge des connexions aux fournisseurs LLM (Groq, OpenRouter), de la génération répétée, de la vérification complémentaire par IA et des tests.

> **Principe fondamental :** le score mesure la **stabilité** des réponses recueillies, pas leur **exactitude factuelle**.

## État d'avancement

| Version | Contenu | Statut |
|---|---|---|
| **V0.1** | Étape 1 : connexion Groq / OpenRouter, erreurs normalisées, tests sur faux serveur | ✅ livré (essais réels à faire) |
| V0.2 | Étape 2 : adaptateurs + format de retour commun (`backend/providers/`) | à venir |
| V0.3 | Étape 3 : génération de N appels successifs, résultats partiels | à venir |
| V0.4 | Étape 4 : vérification complémentaire par IA | à venir |
| V0.5 | Étape 6 : tests d'acceptation, documentation finale | à venir |
| Hors V1 | Étape 5 : étude CUDA / LLM local (exploratoire) | après V1 |

Le mode local / CUDA est **hors périmètre de la V1** : le fonctionnement cloud/API ne dépend pas de CUDA.

## Prérequis
- Ubuntu Linux (ou équivalent), Python ≥ 3.10
- Une clé API Groq et une clé API OpenRouter

## Installation

```bash
# depuis la racine du dépôt
python3 -m venv .venv
source .venv/bin/activate
pip install -r ia/requirements.txt

cp .env.example .env
# puis éditer .env et renseigner GROQ_API_KEY et OPENROUTER_API_KEY
```

### Variables du `.env`

| Variable | Rôle | Exemple |
|---|---|---|
| `GROQ_API_KEY` | Clé Groq (secrète) | — |
| `OPENROUTER_API_KEY` | Clé OpenRouter (secrète) | — |
| `GROQ_MODEL` | Modèle Groq par défaut | `openai/gpt-oss-20b` |
| `OPENROUTER_DEFAULT_MODEL` | Modèle OpenRouter par défaut | `openai/gpt-oss-20b` |
| `PORT` | Port du serveur | `8765` |
| `LLM_TIMEOUT_SECONDS` | Délai maximal d'un appel | `45` |

Les noms de modèles sont des **exemples** : à confirmer selon la disponibilité chez les fournisseurs et pour votre compte.

## Utilisation (V0.1)

```bash
python ia/scripts/test_groq.py
python ia/scripts/test_openrouter.py
```

Options communes : `--prompt "..."`, `--model <id>`, `--timeout <s>`, `--api-key <clé>`.

Sortie en cas de succès :
```
[groq] OK  modèle=...  durée=0.42s
<texte de la réponse>
```
Sortie en cas d'échec (code de retour 1) :
```
[groq] ÉCHEC  code=auth_error  Clé API invalide ou accès refusé
```

### Codes d'erreur normalisés

| Code | Signification |
|---|---|
| `missing_key` | Clé absente du `.env` (aucune requête envoyée) |
| `auth_error` | Clé invalide ou accès refusé (HTTP 401/403) |
| `model_not_found` | Modèle introuvable (HTTP 404) |
| `rate_limit` | Quota ou débit dépassé (HTTP 429) |
| `bad_request` | Requête refusée (HTTP 400/422) |
| `timeout` | Délai dépassé |
| `network_error` | Fournisseur injoignable |
| `provider_error` | Erreur côté fournisseur (HTTP ≥ 500) |
| `bad_response` | Réponse mal formée ou vide |

## Tests

```bash
python -m pytest ia/tests -q
```

Les tests utilisent un faux serveur HTTP local : **aucun appel réel, aucun quota consommé**. Ils couvrent le succès, la clé absente, chaque code HTTP, le délai dépassé, l'erreur réseau, les réponses mal formées et la non-divulgation de la clé.

Tests d'échec réels (manuels) : voir le tableau dans [`NOTE_ETAPE1.md`](NOTE_ETAPE1.md).

## Structure

```
ia/
├── README.md              # ce fichier
├── NOTE_ETAPE1.md         # notes d'essais, tableau des modèles testés
├── requirements.txt
├── scripts/
│   ├── llm_probe.py       # sonde commune (stdlib), erreurs normalisées
│   ├── test_groq.py
│   └── test_openrouter.py
└── tests/
    ├── conftest.py
    └── test_probe.py
```
Cette structure est provisoire : à l'étape 2, le code migrera vers `backend/providers/` (après validation avec le responsable back-end).

## Sécurité
- Les clés vivent **uniquement** dans `.env`, côté serveur, ignoré par Git.
- Aucune clé n'est écrite dans le code, ni affichée dans les messages d'erreur.
- Avant de committer : `git status` ne doit jamais lister `.env`.

## Limites connues
- Les endpoints et les codes HTTP sont à confirmer avec la documentation actuelle des fournisseurs.
- Le code HTTP renvoyé pour un « modèle inconnu » (404 ou 400) peut varier selon le fournisseur.
- La sonde est un prototype : elle sera remplacée par les adaptateurs de l'étape 2.
