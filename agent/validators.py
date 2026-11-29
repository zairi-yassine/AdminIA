from __future__ import annotations

import re
import unicodedata
from datetime import datetime

_CIN_PATTERN = re.compile(r"^[A-Z]{1,2}\d{4,7}$")
_AMOUNT_PATTERN = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(k|m|millions?|mille|mad|dh|dhs)?\s*$", re.IGNORECASE)

_NUMERIC_KEYS = {
    "montant_capital",
    "capital_social",
    "chiffre_affaires_prevu",
}
_INT_RANGES: dict[str, tuple[int, int]] = {
    "nombre_associes":        (2, 50),
    "nombre_salaries_prevus": (0, 100_000),
}
_DATE_KEYS = {"date_debut_activite", "date_constitution"}
_ENUM_VALUES: dict[str, dict[str, str]] = {
    "regime_tva": {
        "encaissements": "encaissements",
        "encaissement":  "encaissements",
        "debit":         "debit",
    },
    "type_deposant": {
        "personne physique": "personne physique",
        "physique":          "personne physique",
        "personne morale":   "personne morale",
        "morale":            "personne morale",
        "societe":           "personne morale",
    },
    "type_marque": {
        "verbale":    "verbale",
        "figurative": "figurative",
        "mixte":      "mixte",
    },
}


def _norm(text: str) -> str:
    return unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode().strip()


def validate_field(key: str, raw_value: str) -> tuple[bool, str | None, str]:
    """Validate and normalize a user-provided field value during collection.

    Returns (is_valid, error_message, normalized_value).
    """
    value = raw_value.strip()
    if not value:
        return False, "Merci d'indiquer une réponse (ou écrivez **passer** pour continuer).", value

    if key == "cin":
        compact = re.sub(r"[\s-]+", "", value).upper()
        if not _CIN_PATTERN.match(compact):
            return (
                False,
                "Le numéro de CIN marocaine comporte généralement 1 ou 2 lettres suivies de 4 à 7 chiffres (ex : `AB123456`).",
                value,
            )
        return True, None, compact

    if key in _NUMERIC_KEYS:
        cleaned = re.sub(r"(?<=\d)[\s\u00a0]+(?=\d)", "", value)
        match = _AMOUNT_PATTERN.match(cleaned)
        if not match:
            return False, "Indiquez un montant numérique en MAD (ex : `10000`, `10k`, `100 000`).", value
        amount = float(match.group(1).replace(",", "."))
        unit = (match.group(2) or "").lower()
        if unit in ("k", "mille"):
            amount *= 1_000
        elif unit.startswith("m") and unit != "mad":
            amount *= 1_000_000
        if key in ("montant_capital", "capital_social") and amount < 1:
            return False, "Le capital social minimum légal d'une SARL / SARL AU est de `1` MAD.", value
        formatted = f"{int(amount) if amount.is_integer() else amount} MAD"
        return True, None, formatted

    if key in _INT_RANGES:
        low, high = _INT_RANGES[key]
        if not value.isdigit():
            return False, f"Indiquez un nombre entier entre {low} et {high}.", value
        num = int(value)
        if num < low or num > high:
            return False, f"La valeur doit être comprise entre {low} et {high}.", value
        return True, None, str(num)

    if key in _DATE_KEYS:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                return True, None, parsed.strftime("%d/%m/%Y")
            except ValueError:
                continue
        return False, "Indiquez une date valide au format `JJ/MM/AAAA` (ex : `15/03/2026`).", value

    if key in _ENUM_VALUES:
        normalized = _norm(value)
        for alias, canonical in _ENUM_VALUES[key].items():
            if alias in normalized:
                return True, None, canonical
        choices = ", ".join(sorted(set(_ENUM_VALUES[key].values())))
        return False, f"Choisissez l'une des options suivantes : {choices}.", value

    if len(value) < 2:
        return False, "Votre réponse semble trop courte. Pouvez-vous préciser ?", value

    return True, None, value
