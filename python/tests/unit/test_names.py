import pytest

from dossier.common.names import HIT_THRESHOLD, block_keys, keys, matchable, phonetic, score, tokens


def test_tokens_drop_accents_punctuation_particles_and_legal_forms() -> None:
    assert tokens("José de la Peña, S.R.L.") == ["JOSE", "PENA"]
    assert tokens("Omar\u2011Farid\u00a0Salem") == ["OMAR", "FARID", "SALEM"]
    assert tokens("F\uff0eA\uff0eR\uff0e") == ["FAR"]


def test_near_matches_share_a_block() -> None:
    assert set(block_keys("Ramiros Quintanas")) & set(block_keys("RAMIRO QUINTANA"))
    assert set(block_keys("Raimiro Quientana")) & set(block_keys("RAMIRO QUINTANA"))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("GONZALEZ", "GONSALES"),
        ("IBARRA", "IVARRA"),
        ("HERNAN", "ERNAN"),
        ("GIMENEZ", "JIMENES"),
        ("LLANOS", "YANOS"),
        ("QUIROGA", "KIROGA"),
    ],
)
def test_spanish_spelling_variants_share_a_key(a: str, b: str) -> None:
    assert phonetic(a) == phonetic(b)


@pytest.mark.parametrize(
    ("query", "candidate"),
    [
        ("Jose Perez Gonzales", "JOSÉ PÉREZ GONZÁLEZ"),
        ("HECTOR DANIEL SOSA", "SOSA, Hector Danilo"),
        ("ANA QUIROGA", "ANA BELEN QUIROGA"),
        ("Pampa Sur Logistica SRL", "PAMPA SUR LOGISTICA S.R.L."),
    ],
    ids=["accents-and-seseo", "order-and-one-letter", "missing-middle-name", "legal-form"],
)
def test_near_matches_are_hits(query: str, candidate: str) -> None:
    assert score(query, candidate) >= HIT_THRESHOLD


@pytest.mark.parametrize(
    ("query", "candidate"),
    [
        ("JUAN PEREYRA", "PEDRO PEREYRA"),
        ("JUAN CARLOS PEREYRA", "RAMIRO PEREYRA VALDEZ"),
        ("SOSA", "SOSA HECTOR DANILO"),
        ("Rio Claro Alimentos", "RIO CLARO MINERIA"),
    ],
    ids=["same-surname", "shared-surname-only", "surname-alone", "same-prefix-company"],
)
def test_unrelated_names_are_not_hits(query: str, candidate: str) -> None:
    assert score(query, candidate) < HIT_THRESHOLD


def test_keys_are_the_phonetic_tokens() -> None:
    assert keys("Héctor Daniel Sosa") == ["DANYEL", "EKTOR", "SOSA"]
    assert score("", "ANYONE") == 0.0


def test_token_order_and_initials_as_written_do_not_change_the_score() -> None:
    assert score("Juan José Pérez", "J. Josep Pérez") == score("José Juan Pérez", "J. Josep Pérez")
    assert score("H. Sosa", "SOSA, Hector Danilo") == score("E. Sosa", "SOSA, Ernesto Danilo")
    assert score("H. Sosa", "SOSA, Hector Danilo") >= HIT_THRESHOLD
    assert score("R. Q.", "RAMIRO QUINTANA") == 0.0


def test_long_names_pair_tokens_independently_of_order() -> None:
    a = score("C. Celina Lopez Perez", "Clara Celia Maria Ana Lopez Perez Diaz Soto")
    assert a == score("C. Celina Lopez Perez", "Celia Clara Maria Ana Lopez Perez Diaz Soto")
    assert not matchable("C. A. F.")
