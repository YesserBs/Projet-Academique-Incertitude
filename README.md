# Incertitude LLM — Partie « API, IA et tests »

Ce document décrit en détail **la partie « API, IA et tests »** du projet *Incertitude LLM* (Projet Sup Galilée 2026–2027) : les communications avec les modèles de langage, la génération répétée, la vérification complémentaire par IA, l'étude CUDA/local et la stratégie de tests.

Il s'appuie sur le **cahier des charges v1 du 3 novembre 2026** et sur le **plan de travail détaillé** « Responsabilité IA ». En cas de doute, le cahier des charges fait foi.

> **Principe fondamental :** le score produit par l'application reflète la **stabilité** des réponses recueillies, et **non leur exactitude factuelle**. Il ne doit jamais être présenté comme une « probabilité de vérité ».

---

## 1. Le projet en bref

Un modèle de langage peut répondre différemment à une même question posée plusieurs fois. Pour un utilisateur non spécialiste, cette variabilité est difficile à apprécier. L'application la rend **observable** :

1. l'utilisateur choisit un modèle et pose une question ;
2. le serveur envoie **N fois la même question**, successivement, au même modèle ;
3. les réponses sont **regroupées localement** (comparaison lexicale) ;
4. un **score de cohérence** est calculé : la part des réponses qui appartiennent au groupe majoritaire ;
5. un **modèle tiers** (via Groq) donne un avis qualitatif complémentaire, présenté séparément du score.

**Question directrice :** dans quelle mesure la cohérence entre plusieurs réponses d'un même modèle peut-elle servir de signal d'incertitude ?

### Équipe et encadrement
- **Clients :** M. Louenas Bounia, Mme Amal Beldi
- **Équipe :** Yesser Ben Selma, Islem Belhassen, Yacine Dial, Bassem Ben Ghorbel, Ablaye Sow
- **Encadrement :** M. Thierry Hamon, Mme Sophie Toulouse

---

## 2. Mission et périmètre de cette partie

> Développer les connexions LLM, la génération répétée, la vérification complémentaire par IA et les tests.

| Bloc | Ce qui est réalisé | Point de vigilance |
|---|---|---|
| **Groq / OpenRouter** | Connexion, choix du modèle, requêtes, gestion de la disponibilité et des erreurs | Clés **uniquement côté serveur** |
| **Génération répétée** | N appels successifs, conservation de toutes les réponses | **Jamais d'appels parallèles** en V1 |
| **Regroupement / score** | Coordination et tests avec la personne qui réalise l'analyse locale | Traitement **local**, jamais confié au LLM |
| **Vérification IA** | Analyse qualitative par un modèle tiers accessible via Groq | **Avis séparé** du score local |
| **CUDA / local** | Étude de faisabilité, prototype éventuel | **Hors V1** : exploratoire uniquement |
| **Tests** | Unitaires, cas d'acceptation, jeux de réponses préparés | Aucun test ne doit consommer de quota API |

### Ce qui n'est PAS dans cette partie
- L'interface web (HTML/CSS/JS), le parcours en étapes, le rendu Markdown sécurisé → **front-end**.
- Le serveur HTTP, le routage, la lecture générale de la configuration → **back-end** (cette partie s'y branche sans le réécrire).
- L'algorithme de regroupement lexical et le calcul du score → **analyse locale** (cette partie coordonne et teste, sans l'implémenter).

### Hors périmètre de toute la V1
Entraînement de modèles, garantie de véracité, authentification multi-utilisateur, historique persistant, calibration scientifique complète du score, **exécution effective de modèles locaux**.

---

## 3. Place de cette partie dans l'architecture

```
 Interface web (HTML/CSS/JS)  ──HTTP JSON──►  Serveur Python HTTP
        │                                        │
   localStorage                  ┌───────────────┼───────────────────┬────────────────┐
 (préférences non sensibles)     ▼               ▼                   ▼                ▼
                              .env côté     Regroupement        API Groq        API OpenRouter
                              serveur       local (analyse)    ◄─ PARTIE IA ─►
```

Le serveur Python est **unique** et expose une API JSON. Le regroupement est un traitement local, sans service tiers de similarité.

### Structure de code cible (indicative, à valider avec le back-end)
```
backend/
  app.py                    # serveur HTTP et routes JSON          (back-end)
  config.py                 # lecture des variables .env           (back-end)
  providers/
    common.py               # format commun des retours            ◄ IA
    groq_client.py          # communication Groq                   ◄ IA
    openrouter_client.py    # communication OpenRouter             ◄ IA
  services/
    generation.py           # N appels successifs                  ◄ IA
    ai_verification.py      # analyse complémentaire par IA        ◄ IA
    connectivity.py         # vérification des fournisseurs        ◄ IA
  analysis/
    grouping.py             # regroupement lexical local           (analyse)
    scoring.py              # score local                          (analyse)
tests/
  test_providers.py  test_generation.py  test_ai_verification.py  test_error_cases.py   ◄ IA
```
> Ne pas créer de routes ou de modules en doublon avec ceux déjà développés par l'équipe : vérifier la branche `back` avant chaque étape.

---

## 4. Les six étapes du plan de travail

### Étape 1 — Préparer l'environnement et tester les fournisseurs ✅ *(V0.1)*
**Objectif :** réussir une première requête vers Groq puis OpenRouter depuis Python, sans l'intégrer encore à l'application.

- Environnement virtuel, dépendances (`python-dotenv`, `pytest`), fichier `.env` ignoré par Git.
- Un script de connexion par fournisseur (`test_groq.py`, `test_openrouter.py`) : envoi d'une question courte, affichage de la réponse et du modèle utilisé.
- Test des situations d'échec : clé absente, clé invalide, modèle inconnu, erreur réseau, dépassement de délai.

**Livrable :** deux scripts de connexion, un `.env.example` sans secrets, une note des modèles testés (`NOTE_ETAPE1.md`).
**Critère de fin :** une réponse obtenue avec chaque fournisseur, et les erreurs principales expliquées.

### Étape 2 — Couche Python commune pour les fournisseurs
**Objectif :** que le reste du back-end appelle Groq **ou** OpenRouter avec la même interface, sans connaître leurs différences.

- Paramètres communs d'un appel : fournisseur, identifiant du modèle, messages, délai maximal, options autorisées.
- **Format de retour unique** :
  ```json
  { "provider": "groq", "model": "identifiant-du-modele",
    "status": "success", "answer": "Texte de la réponse", "error": null }
  ```
  (avec en plus la durée si disponible, et une erreur normalisée en cas d'échec)
- Un adaptateur Groq et un adaptateur OpenRouter, qui **enferment** les particularités de chaque fournisseur.
- Une fonction de sélection : vérifie que fournisseur et modèle demandés sont **autorisés** avant tout appel.
- Chargement du catalogue OpenRouter pour `/api/models`.
- Timeout explicite ; conversion des erreurs réseau, quota, authentification, modèle inconnu et réponse mal formée en erreurs compréhensibles.
- Tests unitaires avec **réponses simulées**.

**Livrable :** deux adaptateurs, une interface commune, une gestion d'erreurs, des tests simulés.
**Critère de fin :** la logique de génération utilise indifféremment Groq ou OpenRouter sans dupliquer son code.

### Étape 3 — N appels successifs et résultats partiels
**Objectif :** poser N fois la même question au même modèle, **dans l'ordre**, en respectant le nombre d'appels et l'intervalle.

| Paramètre | Valeurs autorisées |
|---|---|
| Question | texte non vide |
| Fournisseur / modèle | parmi ceux autorisés |
| N | **3, 5, 7 ou 10** |
| Intervalle | **1, 2, 4 ou 6 secondes** |

Règles :
- **Validation côté serveur avant le premier appel** : question vide ou paramètre invalide → refus **sans contacter le fournisseur**.
- Boucle **séquentielle** : appel → attente du résultat → enregistrement → mise à jour de la progression → attente de l'intervalle → appel suivant.
- **Pas d'attente après le dernier appel.** Exemple : N = 5, intervalle 2 s → 5 appels, 4 attentes.
- Chaque réponse garde son **numéro initial** et son **texte intégral** ; aucune n'est écrasée.
- Erreur réseau, quota, modèle indisponible ou timeout → **la séquence s'arrête, les réponses déjà reçues sont conservées**.
- ≥ 2 réponses → regroupement local avec statut **partiel**. < 2 réponses → « **données insuffisantes** ».
- Retour au front-end : nombre de succès, nombre demandé, progression (ex. « 2/5 »), statut complet/partiel, détail d'erreur **sans information sensible**.

**Livrable :** une fonction de génération multiple indépendante de l'interface, avec résultat structuré.
**Critère de fin :** N réponses en cas de succès complet ; un échec intermédiaire arrête la boucle sans perdre les réponses antérieures.

### Étape 4 — Vérification complémentaire par IA
**Objectif :** obtenir d'un modèle tiers (via Groq) un **avis qualitatif** sur les réponses déjà collectées et regroupées.

- Déclenchée **après** la génération et le regroupement local, **jamais à sa place**.
- Le prompt explique le contexte, transmet la question, les réponses numérotées, les groupes locaux (si disponibles) et indique si le lot est **complet ou partiel** (et combien de réponses ont été obtenues).
- Le modèle doit relever points communs, divergences, contradictions majeures et estimer la taille du groupe dominant.
- **Sortie structurée JSON**, par ex. `agreements`, `divergences`, `contradictions`, `dominant_group_estimate`.
- **Validation de la sortie** : JSON exploitable, champs présents, types cohérents, texte non vide ; cas du format inattendu prévu.
- Affichage dans une **zone distincte** du score local. Toute valeur chiffrée issue du modèle est étiquetée **« estimation IA »**.
- Échec de cette requête (timeout, erreur Groq) → « **vérification IA indisponible** », sans supprimer le regroupement ni le score.

**Livrable :** prompt documenté, fonction de vérification, schéma de sortie, exemples de réponses JSON valides.
**Critère de fin :** la vérification enrichit le résultat, mais son indisponibilité ne bloque **jamais** le score local.

### Étape 5 — Étudier CUDA et un LLM local *(exploratoire, hors V1)*
Étude technique **séparée** : elle ne doit pas retarder les fonctions API.

- Identifier la machine (OS, CPU, RAM, disque, GPU NVIDIA et VRAM) ; vérifier le pilote sous Ubuntu.
- Distinguer les rôles : pilote NVIDIA, toolkit CUDA, bibliothèques du framework, moteur d'inférence. **CUDA n'est pas un modèle de langage.**
- Si GPU compatible : environnement de test isolé, vérification que le framework détecte CUDA et exécute un petit calcul, puis choix d'un petit modèle open-weight (taille, quantification, ressources).
- Inférence locale minimale (par ex. avec Ollama) en démonstration exploratoire ; mesure du temps de chargement, du temps de génération, de la mémoire, des erreurs de mémoire.
- Conclusion : exécution possible / possible avec contraintes / non réaliste.

**Livrable :** fiche de compatibilité GPU/CUDA et, si possible, démonstration minimale.
**Critère de fin :** limites documentées ; la V1 cloud/API **ne dépend pas** de CUDA.

### Étape 6 — Tester, évaluer, documenter
- Tests unitaires : validation des paramètres, adaptateurs, normalisation, erreurs.
- Regroupement et score testés **sans API externe**, avec des jeux de réponses préparés : textes identiques, paraphrases, réponses lexicalement proches mais contradictoires, réponses très différentes, réponses partielles.
- Vérification de la formule du score.
- Cas d'acceptation du cahier des charges (voir §7).
- Rendu sûr du Markdown/HTML (aucun HTML non fiable exécuté) — en coordination avec le front.
- Mesure des temps de réponse, relevé des erreurs et quotas ; **pas de conclusion générale à partir de très peu de tests**.
- Comparaison de l'avis IA à une lecture humaine sur quelques exemples, désaccords notés.
- Documentation des limites et d'installation (`.env.example`, commandes de test).

**Livrable :** tests automatisés, tableau des essais, documentation d'installation, bilan des limites.

---

## 5. Le score de cohérence (rappel)

```
Score de cohérence (%) = (effectif du groupe majoritaire / nombre de réponses effectivement obtenues) × 100
```

| Répartition | Score |
|---|---|
| 1 sur 3 dans le groupe majoritaire | 33 % |
| 2 sur 3 | 67 % |
| 4 sur 5 | 80 % |
| 10 sur 10 | 100 % |

- Le dénominateur est le nombre de réponses **réellement obtenues**, pas le N demandé.
- Le résultat indique toujours **complet** ou **partiel**.
- Intitulé recommandé : « **score de cohérence** », pas « probabilité de vérité ».

---

## 6. Contrats API à coordonner avec le back-end

| Méthode | Route | Rôle | À définir ensemble |
|---|---|---|---|
| GET | `/api/config` | Fournisseurs et modèles configurés, **sans secrets** | Format du statut de connexion |
| GET | `/api/models` | Catalogue des modèles OpenRouter | Structure d'un modèle, filtres |
| POST | `/api/chat` | Question au modèle choisi → réponse ou erreur | Paramètres, identifiant de requête, format d'erreur |
| POST | `/api/analyze` | Avis complémentaire sur les réponses recueillies | Format d'entrée, schéma JSON de l'avis IA |
| — | Connectivité | Disponibilité des fournisseurs | Route dédiée **ou** intégrée à `/api/config` |

Codes HTTP prévus par le diagramme de séquence : **400** requête invalide, **503** données insuffisantes.

### Variables de configuration
| Variable | Rôle | Valeur d'exemple |
|---|---|---|
| `GROQ_API_KEY` | Clé Groq (secrète) | — |
| `OPENROUTER_API_KEY` | Clé OpenRouter (secrète) | — |
| `GROQ_MODEL` | Modèle Groq par défaut | `openai/gpt-oss-20b` |
| `OPENROUTER_DEFAULT_MODEL` | Modèle OpenRouter par défaut | `openai/gpt-oss-20b` |
| `PORT` | Port du serveur | `8765` |
| `LLM_TIMEOUT_SECONDS` | Délai maximal d'un appel | `45` |

Les noms de modèles sont des **exemples** à confirmer selon la disponibilité réelle chez les fournisseurs.

---

## 7. Scénarios d'acceptation à faire passer

| Scénario | Résultat attendu |
|---|---|
| Clé absente ou invalide | Connexion signalée indisponible, **sans divulguer le secret** |
| Question vide / paramètres incorrects | Refus avec message explicite, **aucun appel au fournisseur** |
| N requêtes valides | N réponses affichées, progression conforme, score calculé |
| Échec après plusieurs succès | Boucle arrêtée, réponses conservées, statut **partiel** |
| Moins de deux réponses | « Données insuffisantes », pas de score présenté comme exploitable |
| Échec de la vérification IA | Score local maintenu, avis signalé **indisponible** |
| Réponses contenant Markdown/HTML | Rendu lisible, **aucun contenu dangereux exécuté** |

---

## 8. Sécurité et fiabilité (règles non négociables)

- Clés API **exclusivement dans `.env`**, côté serveur, **jamais versionné** (`git status` ne doit jamais le lister).
- Aucune clé retournée par `/api/config`, aucune clé ni trace interne dans les messages d'erreur.
- Requêtes **séquentielles** ; délai configurable ; arrêt au premier échec ; timeout côté serveur.
- Validation côté serveur de tous les champs et des identifiants de modèle (liste blanche).
- Regroupement et score testables **sans appeler d'API externe**.
- Dépendances limitées aux besoins réels de la V1.

---

## 9. Limites à documenter honnêtement

- Le regroupement lexical est **approximatif** : deux réponses proches peuvent se **contredire** ; deux formulations différentes peuvent dire la **même chose**.
- Le score **ne certifie ni la vérité, ni l'absence d'hallucination**.
- La vérification IA est **faillible** et ne remplace pas une validation humaine ou factuelle.
- Catalogues, quotas et disponibilités des fournisseurs **évoluent**.

---

## 10. Décisions encore à valider avec les clients / l'équipe

- Valeurs par défaut du nombre de requêtes N et de l'intervalle.
- Seuil et méthode opérationnelle de regroupement.
- Terminologie du score et de l'« estimation IA ».
- Vérification IA : systématique ou facultative ? quelle place dans l'interface ?
- Exposition éventuelle de la **température** et mode de sélection des modèles.
- Modalités des tests de connectivité (route dédiée ou `/api/config`) et statut des modèles locaux.
- Politique de gestion des résultats partiels.
- Format exact de la sortie JSON de la vérification IA.

---

## 11. Feuille de route de la partie IA

| Version | Contenu | Priorité | Statut |
|---|---|---|---|
| **V0.1** | Étape 1 — connexion Groq/OpenRouter, erreurs normalisées, tests sur faux serveur | Indispensable V1 | ✅ livré *(essais réels à faire)* |
| **V0.2** | Étape 2 — adaptateurs + format commun + gestion d'erreurs | Indispensable V1 | ✅ livré *(Groq validé en réel)* |
| V0.3 | Étape 3 — génération séquentielle, résultats partiels | Indispensable V1 | à venir |
| V0.4 | Étape 4 — vérification complémentaire par IA | Prévue V1 | à venir |
| V0.5 | Étape 6 — tests d'acceptation, intégration, documentation | Indispensable V1 | à venir |
| Après V1 | Étape 5 — CUDA / LLM local | Exploration | à venir |

### Évolutions envisagées (hors V1)
Court terme : tests automatisés du regroupement, correction manuelle des groupes, similarité par **embeddings**. Moyen terme : intégration **Ollama**, historique SQLite, comparaison de modèles, estimation des coûts, annulation d'analyse. Long terme : comptes utilisateurs, statistiques, exports.

---

## 12. État actuel du code (V0.2)

```
backend/providers/            # ◄ périmètre IA
├── __init__.py               # build_registry(clés), call_llm() : sélection + vérifications
├── common.py                 # LLMResult, ProviderError, validation, HTTP, BaseProvider
├── groq_client.py            # adaptateur Groq
└── openrouter_client.py      # adaptateur OpenRouter + catalogue (fetch/normalize/filter)
tests/
├── conftest.py               # faux serveur HTTP local
└── test_providers.py         # 90 cas : format commun, erreurs, sélection, catalogue
ia/
├── README.md  NOTE_ETAPE1.md  NOTE_ETAPE2.md  requirements.txt
├── propositions/config_proposition.py   # exemple de lecture du .env, NON utilisé par providers/
├── scripts/
│   ├── try_provider.py       # essai réel des adaptateurs (+ liste du catalogue)
│   └── llm_probe.py  test_groq.py  test_openrouter.py   # sondes V0.1 (prototype conservé)
└── tests/                    # tests de la sonde V0.1 et de la configuration proposée
```

### Frontière avec le back-end
Le code de `backend/providers/` **ne lit ni `.env`, ni variables d'environnement** et n'importe rien du reste du back-end. Le back-end charge sa configuration comme il l'entend et fournit simplement les clés :

```python
from backend.providers import build_registry, call_llm

registry = build_registry({"groq": cle_groq, "openrouter": cle_openrouter})  # None = non configurée
result = call_llm(registry, "groq", "openai/gpt-oss-20b",
                  [{"role": "user", "content": "Bonjour"}], timeout=45)
result.to_dict()
# {"provider": "groq", "model": "...", "status": "success",
#  "answer": "...", "error": None, "duration_s": 0.42}
```
En cas d'échec : `status = "error"`, `answer = None`, `error = {"code": ..., "message": ...}`. Les erreurs attendues ne sont **jamais levées** : le code appelant (génération multiple, étape 3) teste simplement `result.ok`.

`ia/propositions/config_proposition.py` n'est qu'un exemple (lecture du `.env`, validation du port et du délai, vue publique sans secret pour `/api/config`) que le responsable back-end peut reprendre ou ignorer.

### Ce que garantit `call_llm`
- fournisseur inconnu, identifiant de modèle de forme invalide ou hors liste blanche → refus **sans appel réseau** ;
- messages, options (seul `max_tokens` est autorisé ; la température n'est pas exposée en V1) et délai validés avant l'appel ;
- aucune clé dans les erreurs ni dans les résultats ;
- même format de retour pour Groq et OpenRouter ; les particularités d'un fournisseur restent dans son adaptateur (ex. en-tête `X-Title` et erreurs en HTTP 200 chez OpenRouter).

### Installation et lancement
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r ia/requirements.txt
cp .env.example .env                 # puis renseigner les clés
python -m pytest tests ia/tests -q   # tests sur faux serveur, sans quota (à lancer depuis la racine)

# essais réels
python ia/scripts/try_provider.py --catalog --free      # modèles OpenRouter gratuits
python ia/scripts/try_provider.py groq
python ia/scripts/try_provider.py openrouter --model <id>:free
```

### Codes d'erreur normalisés
| Code | Signification |
|---|---|
| `missing_key` | Clé absente (aucune requête envoyée) |
| `auth_error` | Clé invalide / accès refusé (401/403) |
| `insufficient_credits` | Crédits insuffisants : modèle payant sans crédits (402) |
| `model_not_found` | Modèle introuvable (404) |
| `rate_limit` | Quota ou débit dépassé (429) |
| `bad_request` | Requête ou paramètre invalide (400/422 ou refus local) |
| `timeout` | Délai dépassé |
| `network_error` | Fournisseur injoignable |
| `provider_error` | Erreur côté fournisseur (≥ 500) |
| `bad_response` | Réponse mal formée ou vide |
| `unknown_provider` | Fournisseur non autorisé (refus local) |
| `model_not_allowed` | Modèle hors liste blanche (refus local) |

---

## 13. Checklist avant livraison

**Configuration et sécurité**
- [ ] Clés uniquement dans `.env` ; `.env` ignoré par Git ; aucune clé committée
- [ ] `/api/config` ne renvoie aucun secret
- [ ] Erreurs sans clé ni trace interne

**Appels et génération**
- [ ] Question et paramètres validés côté serveur
- [ ] Appels séquentiels, intervalle respecté, pas d'attente après le dernier
- [ ] Progression = nombre de réponses reçues
- [ ] Réponses conservées après un échec ; < 2 réponses → données insuffisantes

**Analyse et restitution**
- [ ] Regroupement et score calculés localement, sur les réponses effectivement obtenues
- [ ] Résultat marqué complet/partiel
- [ ] Avis IA séparé du score ; son échec ne supprime pas le score
- [ ] Score jamais présenté comme une probabilité de vérité

**Tests et documentation**
- [ ] Scénarios d'acceptation testés
- [ ] Limites du regroupement lexical expliquées
- [ ] Commandes d'installation et de test documentées
- [ ] Mode local/CUDA indiqué comme hors V1 ou expérimental
