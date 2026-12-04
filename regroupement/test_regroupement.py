import pytest
from regroupement import normaliser, mots, jaccard, dice, regrouper


def test_normaliser():
    assert normaliser("Été À Paris") == "ete a paris"


def test_mots_courts_ignores():
    assert mots("C'est la capitale Canberra") == {"capitale", "canberra"}


def test_jaccard():
    assert jaccard({"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)


def test_empty_sets_have_no_similarity():
    assert jaccard(set(), set()) == 0
    assert dice(set(), set()) == 0


def test_exemple_canberra():
    reps = [(1, "Canberra est la capitale"), (2, "C'est Canberra"), (3, "Sydney")]
    groupes = regrouper(reps)
    assert len(groupes) == 2
    assert [n for n, _ in groupes[0]] == [1, 2]
    assert groupes[1] == [(3, "Sydney")]


def test_texte_complet_et_numero_conserves():
    reps = {7: "Canberra, évidemment", 9: "Sydney"}
    groupes = regrouper(reps)
    assert (7, "Canberra, évidemment") in groupes[0]


def test_accents_et_majuscules():
    groupes = regrouper([(1, "L'ÉTÉ"), (2, "l'ete")], longueur_min=2)
    assert len(groupes) == 1


def test_dice_accepte():
    assert len(regrouper([(1, "Canberra est la capitale"), (2, "C'est Canberra")], mesure="dice")) == 1


def test_reponses_sans_mots_significatifs_ne_sont_pas_regroupees():
    groupes = regrouper([(1, "oui"), (2, "non")])

    assert groupes == [[(1, "oui")], [(2, "non")]]


def test_regroupement_transitif():
    reps = [
        (1, "alpha bravo"),
        (2, "alpha bravo charlie"),
        (3, "bravo charlie"),
    ]

    assert regrouper(reps) == [reps]


def test_liste_vide():
    assert regrouper([]) == []