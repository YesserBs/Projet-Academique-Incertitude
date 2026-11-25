# Note — Étape 1 (V0.1) : connexion Groq / OpenRouter

## Ce qui est livré
- `ia/scripts/llm_probe.py` : sonde commune (stdlib uniquement), erreurs normalisées, clé jamais affichée.
- `ia/scripts/test_groq.py`, `ia/scripts/test_openrouter.py` : deux scripts de connexion.
- `ia/tests/test_probe.py` : 16 tests sur faux serveur local (aucun quota consommé).
- `.env.example` complété (variables du cahier des charges, §7.3).

## Lancer
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r ia/requirements.txt
cp .env.example .env            # puis renseigner les clés
python ia/scripts/test_groq.py
python ia/scripts/test_openrouter.py
python -m pytest ia/tests -q
```

## Tester les situations d'échec (réel)
| Situation | Commande | Code attendu |
|---|---|---|
| Clé absente | retirer la clé du `.env` | `missing_key` |
| Clé invalide | `--api-key bad` | `auth_error` |
| Modèle inconnu | `--model nimporte/quoi` | `model_not_found` (ou `bad_request`) |
| Délai dépassé | `--timeout 0.01` | `timeout` |
| Réseau coupé | couper le Wi-Fi | `network_error` |

## Tableau des modèles testés (à remplir avec les vrais essais)
| Fournisseur | Modèle | Résultat | Durée | Remarque |
|---|---|---|---|---|
| Groq | openai/gpt-oss-20b (exemple du cahier) | ? | ? | |
| OpenRouter | openai/gpt-oss-20b (exemple du cahier) | ? | ? | |

## Limites connues
- Les tests réels n'ont pas pu être exécutés dans l'environnement de rédaction (pas d'accès réseau) : la couche HTTP est validée sur faux serveur uniquement.
- Les endpoints (`api.groq.com/openai/v1`, `openrouter.ai/api/v1`) et les codes HTTP sont à confirmer avec la documentation actuelle des fournisseurs.
- Le mapping 404 vs 400 pour « modèle inconnu » peut varier selon le fournisseur : à constater lors des essais.
