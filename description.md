Sur VS Code, faire `Ctrl+Shift+V` pour visualiser le Markdown.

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
- Voir l'état des modificiations et la branche actuelle : `git status`

le .env est le fichier qui va contenir les clés API (secretes) de chaqu'un, il ne doit jamais etre push sur le répo, il est donc ignoré grace à .gitignore, mais le .env.example nous permet de voir la structure du fichier .env qu'on devrait respecter.

J'ai crée trois branches, ils devraient etre suffisants pour l'instant :
- back
- front
- tests-ia

L'étape suivante est la spécification des besoins, et créer quelques tests, pour que le projet respecte les contraintes des clients