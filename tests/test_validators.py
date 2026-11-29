from agent.validators import validate_field


def test_validate_cin():
    ok, err, norm = validate_field("cin", " ab 123456 ")
    assert ok is True and err is None and norm == "AB123456"

    ok, err, _ = validate_field("cin", "123")
    assert ok is False and err is not None


def test_validate_amounts_and_capital():
    ok, _, norm = validate_field("montant_capital", "10k")
    assert ok is True and norm == "10000 MAD"

    ok, err, _ = validate_field("montant_capital", "0")
    assert ok is False and "1" in err

    ok, err, _ = validate_field("chiffre_affaires_prevu", "beaucoup")
    assert ok is False and err is not None


def test_validate_dates_ints_and_enums():
    ok, _, norm = validate_field("date_debut_activite", "2026-03-15")
    assert ok is True and norm == "15/03/2026"
    assert validate_field("date_debut_activite", "99/99/2026")[0] is False

    assert validate_field("nombre_associes", "1")[0] is False
    assert validate_field("nombre_associes", "3")[0] is True

    ok, _, norm = validate_field("regime_tva", "Débit")
    assert ok is True and norm == "debit"
    assert validate_field("type_marque", "mixte")[0] is True
    assert validate_field("type_marque", "inconnue")[0] is False
