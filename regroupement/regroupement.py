"""Regroupe les réponses qui disent la même chose (similarité de Jaccard ou Dice)."""
import re
import unicodedata

SEUIL_DEFAUT = 0.5   # à valider sur ~20 questions
LONGUEUR_MIN = 4     # les mots de moins de 4 lettres sont ignorés


def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ponctuation."""
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return texte.lower()


def mots(texte: str, longueur_min: int = LONGUEUR_MIN) -> set[str]:
    """Ensemble des mots significatifs d'un texte."""
    return {m for m in re.findall(r"[a-z0-9]+", normaliser(texte)) if len(m) >= longueur_min}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def dice(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return 2 * len(a & b) / (len(a) + len(b))


MESURES = {"jaccard": jaccard, "dice": dice}


def regrouper(reponses, seuil=SEUIL_DEFAUT, mesure="jaccard", longueur_min=LONGUEUR_MIN):
    """
    reponses : liste de (numero, texte) ou dict {numero: texte}.
    Retourne une liste de groupes ; chaque groupe est une liste de (numero, texte complet).
    Deux réponses sont dans le même groupe si leur similarité >= seuil
    (directement ou via une chaîne de réponses proches).
    """
    items = list(reponses.items()) if isinstance(reponses, dict) else list(reponses)
    sim = MESURES[mesure]
    ens = [mots(t, longueur_min) for _, t in items]

    parent = list(range(len(items)))

    def trouver(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if sim(ens[i], ens[j]) >= seuil:
                parent[trouver(j)] = trouver(i)

    groupes: dict[int, list] = {}
    for i, item in enumerate(items):
        groupes.setdefault(trouver(i), []).append(item)
    return list(groupes.values())


if __name__ == "__main__":
    demo = [
        (1, "Canberra est la capitale"),
        (2, "C'est Canberra"),
        (3, "Sydney"),
        (4, "La capitale, c'est Canberra !"),
    ]
    for g in regrouper(demo):
        print(g)