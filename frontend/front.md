# Spécifications front — Incertitude LLM

## Objectif

Créer une interface web permettant de :

1. saisir une question ;
2. choisir un fournisseur ;
3. choisir le nombre de réponses ;
4. choisir un intervalle entre les requêtes ;
5. lancer une analyse ;
6. afficher la progression ;
7. afficher toutes les réponses obtenues ;
8. afficher un pourcentage de cohérence simple ;
9. conserver les résultats déjà obtenus en cas d'erreur.

Une interface verticale et simple est suffisante. Il n'est pas obligatoire de reprendre exactement le design actuel.

## Technologies

- HTML ;
- CSS ;
- JavaScript vanilla ;
- aucune clé API dans le navigateur.

## Fichiers

```text
index.html
styles.css
app.js
```

## Structure minimale

L'application peut être organisée ainsi :

```text
Incertitude LLM

Fournisseur :
[ Groq ]
[ OpenRouter ]

Question :
[                                             ]

Nombre de réponses :
[ 3 ]

Intervalle :
[ 1 seconde ]

[Lancer l'analyse]

Progression : 2/3

Score de cohérence : 66 %

Réponses :
1. Paris est la capitale de la France.
2. La capitale française est Paris.
3. Berlin est la capitale de l'Allemagne.
```

## Éléments HTML attendus

`index.html` doit contenir :

- un titre ;
- un champ `textarea` pour la question ;
- un `select` ou des boutons pour choisir le fournisseur ;
- un `select` pour le nombre de réponses ;
- un `select` pour l'intervalle ;
- un bouton pour lancer l'analyse ;
- une zone de progression ;
- une zone d'erreur ;
- une zone pour le score ;
- une zone pour les réponses ;
- une indication que le score ne garantit pas la vérité.

Exemple simplifié :

```html
<label for="question">Question</label>
<textarea id="question" required></textarea>

<label for="provider">Fournisseur</label>
<select id="provider">
  <option value="groq">Groq</option>
  <option value="openrouter">OpenRouter</option>
</select>

<label for="count">Nombre de réponses</label>
<select id="count">
  <option value="3">3</option>
  <option value="5">5</option>
</select>

<button id="run-button" type="button">
  Lancer l'analyse
</button>

<p id="progress"></p>
<p id="error"></p>
<div id="score"></div>
<div id="answers"></div>
```

## Comportements attendus

### Validation

- la question ne doit pas être vide ;
- le bouton doit être désactivé pendant une analyse ;
- une nouvelle analyse ne doit pas effacer immédiatement les anciennes réponses ;
- une sélection de modèle ou fournisseur invalide doit afficher un message clair ;
- les erreurs doivent être visibles dans la page.

### Envoi des requêtes

Les requêtes doivent être envoyées une par une, jamais en parallèle.

Pour 3 réponses :

```text
Requête 1
Attente
Requête 2
Attente
Requête 3
Affichage des résultats
```

Après chaque réponse, afficher par exemple :

```text
Requêtes effectuées : 2/3
```

Si l'intervalle vaut 1 seconde, attendre une seconde entre deux appels réussis.

### Appel API

La fonction JavaScript doit appeler :

```text
POST /api/chat
```

Avec un corps au format :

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
  "answer": "La capitale de la France est Paris."
}
```

## Affichage des réponses

Chaque réponse doit être :

- visible ;
- numérotée ;
- affichée intégralement ;
- séparée des autres réponses.

Exemple :

```text
Réponse 1
Paris est la capitale de la France.

Réponse 2
La capitale française est Paris.
```

## Calcul du score léger

Pour cette première version, aucun modèle d'embeddings ni modèle NLI n'est nécessaire.

Règles minimales :

1. mettre chaque réponse en minuscules ;
2. retirer les accents ;
3. retirer la ponctuation ;
4. supprimer les mots très courts ;
5. comparer les mots communs ;
6. regrouper les réponses suffisamment proches ;
7. compter la taille du plus grand groupe ;
8. diviser ce nombre par le nombre total de réponses disponibles ;
9. arrondir le pourcentage avec la règle habituelle du langage ;
10. afficher les groupes identifiés.

Exemple :

```text
Réponse 1 : Paris est la capitale de la France.
Réponse 2 : La capitale française est Paris.
Réponse 3 : Berlin est la capitale de l'Allemagne.
```

Résultat attendu :

```text
Groupe 1 : réponses 1 et 2
Groupe 2 : réponse 3
Score : 67 %
```

Selon la convention choisie dans le projet, documenter explicitement si 66.67 % devient 67 % ou 66 %.

## Résultats partiels

Si 5 requêtes sont demandées et que la quatrième échoue :

- les trois premières réponses doivent être conservées ;
- aucun appel suivant ne doit être tenté ;
- les trois réponses doivent rester affichées ;
- le score doit être calculé sur les trois réponses ;
- un message doit indiquer :

```text
Erreur après 3/5 requêtes : le fournisseur est temporairement indisponible.
```

Si aucune réponse n'a été obtenue :

- aucun groupe ne doit être créé ;
- aucun résultat trompeur ne doit être affiché ;
- uniquement l'erreur doit être affichée.

## Erreurs réseau

En cas d'erreur :

- afficher le message renvoyé par le serveur ;
- réactiver le bouton ;
- ne pas remplacer les réponses existantes ;
- arrêter les appels suivants ;
- afficher clairement le nombre de requêtes réalisées.

## Sécurité simple

- ne jamais mettre de clé API dans `app.js` ;
- ne jamais mettre de clé API dans `index.html` ;
- éviter d'insérer directement du HTML non échappé ;
- afficher les textes provenant du serveur comme du texte ;
- ne jamais afficher les détails internes du serveur.

## Fonctionnalités facultatives

- thème clair/sombre ;
- recherche de modèle ;
- catalogue OpenRouter ;
- liste des modèles vérifiés ;
- conservation des modèles dans `localStorage` ;
- vérification complémentaire par une IA ;
- interface en plusieurs étapes ;
- sauvegarde de l'historique ;
- modèles locaux.

## Critères d'acceptation

1. Une question vide est refusée.
2. Une question valide lance les requêtes dans l'ordre.
3. La progression passe de 1/N à N/N.
4. Les réponses sont toutes visibles.
5. Une réponse est numérotée.
6. Un pourcentage est affiché.
7. Les groupes ou leurs réponses sont explicables.
8. Une erreur conserve les réponses déjà obtenues.
9. Le bouton peut être utilisé à nouveau après une erreur.
10. Aucun secret n'est présent dans le code front.

## Texte visuel conseillé

Afficher une phrase rappelant les limites :

```text
Ce score mesure la similitude des réponses. Il ne garantit pas que la réponse est vraie.
```
