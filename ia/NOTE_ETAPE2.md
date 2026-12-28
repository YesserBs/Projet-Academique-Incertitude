# Note — Étape 2 (V0.2) : couche commune pour les fournisseurs

## Livrables
- Deux adaptateurs (`GroqProvider`, `OpenRouterProvider`) derrière une interface commune (`BaseProvider.complete`).
- Format de retour unique `LLMResult` (`provider`, `model`, `status`, `answer`, `error`, `duration_s`).
- Fonction de sélection `call_llm` : vérifie fournisseur, forme du modèle et liste blanche **avant** tout appel.
- Gestion d'erreurs normalisée (12 codes, voir `ia/README.md`), timeout explicite.
- Chargement/filtrage du catalogue OpenRouter pour `/api/models` (id, nom, fournisseur, contexte, gratuit ou non).
- `build_registry` reçoit directement les clés : `backend/providers/` ne dépend d'aucun module du back-end et ne lit pas le `.env`.
- `ia/propositions/config_proposition.py` : exemple de lecture de configuration (non utilisé), à reprendre ou ignorer par le back-end.
- 90 tests des adaptateurs + 9 tests de la configuration proposée, sur faux serveur (aucun quota consommé).

## Décisions à valider avec le responsable back-end
| Sujet | Choix fait ici | À confirmer |
|---|---|---|
| Emplacement | `backend/providers/` et `tests/` à la racine | Pas de doublon avec la branche back ? Le dossier `backend/` existe-t-il déjà ? |
| Configuration | Hors périmètre IA : le back-end fournit les clés à `build_registry` | Qui lit le `.env` et comment ? |
| Erreurs | Retournées dans `LLMResult`, jamais levées | OK pour le serveur HTTP ? |
| Liste blanche de modèles | Paramètre `allowed_models` de `call_llm` | Source : catalogue, config, ou libre ? |
| Format d'erreur de `/api/chat` | `{"code": ..., "message": ...}` | Format final de l'API |
| Connectivité | Non faite (reste à décider : route dédiée ou `/api/config`) | Décision d'équipe |
| Options | Seul `max_tokens` autorisé ; température non exposée | Décision clients |

## Limites connues
- Essais réels : Groq validé (réponse obtenue). OpenRouter : erreur `model_not_found` lisible sur un modèle `:free` retiré ; une réponse réussie reste à constater avec un autre modèle.
- Le catalogue marque « gratuit » des modèles non textuels (ex. `lyria`) : filtrage par type de sortie à prévoir.
- Les statuts HTTP sont mappés de façon générique ; le comportement exact (404 vs 400 pour un modèle inconnu, erreurs en HTTP 200 chez OpenRouter) est à constater lors des essais.
- Le catalogue OpenRouter est rechargé à chaque appel (pas de cache) ; à discuter selon l'usage de `/api/models`.
- La vérification de connectivité (`connectivity.py` du plan) n'est pas encore implémentée.
