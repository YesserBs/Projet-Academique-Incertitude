# Spécifications back — Incertitude LLM

## Objectif

Créer un serveur HTTP léger qui :

- sert l'application web ;
- lit les clés API depuis un fichier `.env` ;
- appelle Groq ou OpenRouter ;
- retourne les réponses au format JSON ;
- valide les données reçues ;
- transforme les erreurs fournisseur en messages compréhensibles ;
- ne transmet jamais les clés API au navigateur.

Une implémentation simple basée sur le serveur HTTP standard de Python est suffisante pour cette version.

## Technologies

- Python ;
- bibliothèque HTTP standard ;
- bibliothèque JSON standard ;
- fichier `.env` chargé manuellement ;
- aucune base de données nécessaire.

## Fichiers

```text
server.py
.env
.env.example
README.md
index.html
styles.css
app.js
```

## Démarrage

Le serveur doit être lançable avec :

```bash
python server.py
```

Adresse locale par défaut :

```text
http://127.0.0.1:8765
```

Le port peut être configuré dans `.env`.

## Configuration

Créer un fichier `.env` avec :

```env
GROQ_API_KEY=clé
GROQ_MODEL=nom-du-modele

OPENROUTER_API_KEY=clé
OPENROUTER_DEFAULT_MODEL=nom-du-modele

PORT=8765
LLM_TIMEOUT_SECONDS=45
```

Règles :

- `.env` ne doit jamais être commité ;
- `.env.example` ne doit contenir aucune vraie clé ;
- les clés ne doivent jamais apparaître dans une réponse JSON ;
- les clés ne doivent jamais être renvoyées vers `index.html` ou `app.js` ;
- les valeurs absentes doivent produire un message explicite.

## Routes attendues

### GET /

Renvoie `index.html`.

Les fichiers `styles.css` et `app.js` doivent aussi être accessibles.

### GET /api/config

Renvoie uniquement des informations publiques.

Exemple :

```json
{
  "groq": true,
  "openrouter": true,
  "groqModel": "nom-du-modele",
  "openrouterDefaultModel": "nom-du-modele"
}
```

Ne renvoie jamais :

- `GROQ_API_KEY` ;
- `OPENROUTER_API_KEY` ;
- aucun autre secret.

### POST /api/chat

Envoie une question à un fournisseur.

Corps attendu :

```json
{
  "provider": "groq",
  "model": "nom-du-modele",
  "message": "Quelle est la capitale de la France ?"
}
```

Réponse attendue :

```json
{
  "answer": "Paris est la capitale de la France."
}
```

Si `model` est vide, le serveur peut utiliser le modèle configuré par défaut.

### POST /api/analyze — facultatif

Demande une vérification complémentaire sur plusieurs réponses.

Corps attendu :

```json
{
  "responses": [
    "Paris est la capitale de la France.",
    "La capitale française est Paris.",
    "Berlin est la capitale de l'Allemagne."
  ]
}
```

Le serveur peut envoyer ces réponses à Groq avec une consigne demandant :

- le nombre approximatif de réponses dans le groupe majoritaire ;
- une courte explication simple ;
- une indication indiquant si les réponses semblent cohérentes ;
- une recommandation de se méfier si elles divergent.

Réponse simplifiée :

```json
{
  "analysis": "2\nLes réponses sont majoritairement cohérentes."
}
```

Cette route peut être absente de la première version légère.

### Route inconnue

Réponse attendue :

```json
{
  "error": "Route non trouvée."
}
```

Code HTTP : `404`

## Validation obligatoire

Le serveur doit rejeter :

- le corps JSON invalide ;
- un corps qui n'est pas un objet JSON ;
- une question vide ;
- une question supérieure à 6000 caractères ;
- un fournisseur inconnu ;
- une clé fournisseur absente ;
- une température hors de l'intervalle 0 à 2 ;
- une liste de réponses vide ;
- plus de 10 réponses ;
- une réponse obtenue au format inattendu.

Erreur de validation :

```json
{
  "error": "Le message est obligatoire."
}
```

Code HTTP : `400`

## Appels aux fournisseurs

### Fournisseur Groq

Paramètres minimaux :

- clé : `GROQ_API_KEY` ;
- modèle : `GROQ_MODEL` ;
- endpoint : API compatible OpenAI ;
- méthode : `POST`.

### Fournisseur OpenRouter

Paramètres minimaux :

- clé : `OPENROUTER_API_KEY` ;
- modèle : `OPENROUTER_DEFAULT_MODEL` ;
- endpoint : API compatible OpenAI ;
- méthode : `POST`.

## Format des appels fournisseurs

Le serveur peut envoyer un corps de ce type :

```json
{
  "model": "nom-du-modele",
  "messages": [
    {
      "role": "user",
      "content": "Quelle est la capitale de la France ?"
    }
  ],
  "stream": false,
  "temperature": 0.2,
  "max_tokens": 500
}
```

Un appel réussi doit :

- avoir un statut HTTP 2xx ;
- contenir une réponse texte ;
- retourner cette réponse sans les données internes du fournisseur ;
- rejeter une réponse vide.

## Gestion des réponses

Le serveur doit extraire uniquement le contenu utile, par exemple :

```text
choices[0].message.content
```

Si :

- la structure est absente ;
- le contenu est absent ;
- le contenu est vide ;

alors renvoyer :

```json
{
  "error": "Réponse inattendue de Groq."
}
```

Code HTTP : `502`

## Gestion des erreurs fournisseur

Le serveur ne doit pas renvoyer brutement les réponses techniques du fournisseur.

Messages attendus :

| Situation | Message |
|---|---|
| Clé absente | La clé GROQ est absente du fichier `.env`. |
| Erreur 429 | Groq limite temporairement les requêtes. Réessayez dans quelques secondes. |
| Erreur 503 | Groq est temporairement indisponible. |
| Erreur 502 | Le fournisseur est temporairement indisponible. |
| Timeout | Groq ne répond pas. Vérifiez votre connexion ou réessayez. |
| Réponse vide | Groq a renvoyé une réponse vide. |
| Réponse inattendue | Réponse inattendue de Groq. |

Exemple de réponse d'erreur :

```json
{
  "error": "Groq est temporairement indisponible."
}
```

Code HTTP : `502`

## Paramètres recommandés

Pour une première version :

- timeout : 45 secondes ;
- température : 0.2 ;
- maximum de 500 tokens par réponse ;
- appels séquentiels depuis le front ;
- pas de streaming ;
- pas de parallélisme serveur.

## Sécurité

- ne jamais journaliser les clés API ;
- ne jamais inclure les clés dans une exception renvoyée ;
- ne jamais accepter un fournisseur inconnu ;
- limiter la taille du message ;
- limiter le nombre de réponses ;
- respecter un timeout ;
- ne pas servir `.env` ;
- ne pas servir les fichiers cachés ;
- ne pas modifier les clés reçues depuis une requête.

## Catalogue OpenRouter — facultatif

Une route optionnelle peut charger les modèles disponibles :

```text
GET /api/models
```

Réponse :

```json
{
  "models": [
    {
      "id": "exemple/model-1",
      "name": "Modèle 1"
    }
  ]
}
```

La première version peut ignorer cette fonctionnalité.

Pour une implémentation complète :

- appeler le catalogue OpenRouter ;
- retirer les modèles d'embeddings ;
- retirer les modèles sans identifiant ;
- gérer les erreurs HTTP ;
- limiter les réponses trop volumineuses.

## Tests manuels minimum

### Test du serveur

1. lancer `python server.py` ;
2. ouvrir l'adresse locale ;
3. vérifier que `index.html` s'affiche ;
4. appeler `/api/config` ;
5. vérifier que les clés API n'apparaissent pas ;
6. appeler `/api/chat` avec une question vide ;
7. vérifier le code HTTP 400 ;
8. appeler `/api/chat` avec une question valide ;
9. vérifier la réponse JSON ;
10. appeler une route inexistante ;
11. vérifier le code HTTP 404.

### Test fournisseur

1. retirer la clé Groq ;
2. appeler `/api/chat` avec Groq ;
3. vérifier un message indiquant que la clé est absente ;
4. remettre une vraie clé ;
5. tester une question courte ;
6. répéter avec OpenRouter ;
7. vérifier que les erreurs réseau sont compréhensibles.

## Critères d'acceptation

1. Le serveur démarre avec `python server.py`.
2. La page principale est servie.
3. `/api/config` est accessible.
4. `/api/chat` accepte une question valide.
5. Le fournisseur inconnu est rejeté.
6. Une question vide est rejetée.
7. Une clé absente produit une erreur claire.
8. Une erreur 429 produit un message compréhensible.
9. Une réponse vide produit une erreur.
10. Une liste invalide est rejetée.
11. Une réponse JSON propre est renvoyée au front.
12. Les clés API ne sont jamais exposées.
