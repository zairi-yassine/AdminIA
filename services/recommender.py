import re
import unicodedata

LEGAL_STATUS_INFO: dict[str, dict] = {
    "auto_entrepreneur": {
        "nom": "Auto-Entrepreneur",
        "description": (
            "Statut simplifié pour les activités individuelles de service, "
            "commerce ou d'artisanat avec chiffre d'affaires plafonné."
        ),
        "avantages": [
            "Inscription rapide via le portail en ligne (rn.auto-entrepreneur.ma)",
            "Comptabilité ultra-simplifiée (pas de bilan obligatoire)",
            "Contribution fiscale libératoire proportionnelle au CA encaissé",
            "Zéro impôt si pas de chiffre d'affaires",
            "Pas de capital minimum requis",
        ],
        "inconvenients": [
            "Plafond CA : 500 000 MAD/an (services/artisanat) ou 2 000 000 MAD/an (commerce/industrie)",
            "Responsabilité illimitée sur le patrimoine personnel",
            "Impossible de récupérer la TVA",
            "Difficile d'embaucher des salariés",
        ],
        "ideal_pour": "Freelances, consultants, artisans et petits commerçants solo sous les plafonds CA",
        "lien_officiel": "https://rn.auto-entrepreneur.ma",
        "procedure_maa": "auto_entrepreneur",
    },
    "sarl_au": {
        "nom": "SARL à Associé Unique (SARL AU)",
        "description": (
            "Société à responsabilité limitée avec un seul associé fondateur. "
            "La forme juridique la plus populaire au Maroc pour les entrepreneurs solo."
        ),
        "avantages": [
            "Capital minimum symbolique : 1 MAD légalement",
            "Responsabilité limitée à l'apport (patrimoine personnel protégé)",
            "Forte crédibilité bancaire et commerciale",
            "IS progressif avec taux réduit pour les petits bénéfices",
            "Facilement transformable en SARL multi-associés",
        ],
        "inconvenients": [
            "Frais de création : ~1 500 à 5 000 MAD",
            "Comptabilité certifiée obligatoire",
            "Durée de création : 1 à 3 semaines",
            "Décisions annuelles formalisées (PV)",
        ],
        "ideal_pour": "Entrepreneur solo dépassant les plafonds Auto-Entrepreneur ou visant des clients B2B",
        "lien_officiel": "https://www.directentreprise.ma",
        "procedure_maa": "sarl_au",
    },
    "sarl": {
        "nom": "SARL (2 à 50 associés)",
        "description": (
            "Société à responsabilité limitée avec plusieurs associés. "
            "Idéale pour les projets d'équipe."
        ),
        "avantages": [
            "Responsabilité limitée à l'apport pour tous les associés",
            "Flexibilité dans la répartition des parts sociales",
            "Capital minimum : 1 MAD",
            "Structure adaptée aux projets multi-fondateurs",
        ],
        "inconvenients": [
            "Nécessite un accord formel entre associés (pacte recommandé)",
            "Gestion plus complexe qu'une SARL AU",
            "Risque de blocage sans pacte d'associés",
        ],
        "ideal_pour": "2 à 50 associés avec parts et responsabilités à répartir",
        "lien_officiel": "https://www.directentreprise.ma",
        "procedure_maa": "sarl",
    },
    "sa": {
        "nom": "Société Anonyme (SA)",
        "description": (
            "Société par actions pour les grands projets capitalistiques. "
            "Structure adaptée aux levées de fonds importantes."
        ),
        "avantages": [
            "Peut faire appel public à l'épargne (Bourse)",
            "Structure optimale pour lever des fonds importants",
            "Crédibilité maximale (banques, investisseurs, partenaires)",
            "Peut avoir un nombre illimité d'actionnaires",
        ],
        "inconvenients": [
            "Capital minimum obligatoire : 300 000 MAD",
            "5 actionnaires minimum",
            "Gouvernance lourde (Conseil d'Administration, DG, Commissaire aux Comptes)",
            "Coûts de fonctionnement élevés",
        ],
        "ideal_pour": "Grands projets, capital >= 300K MAD, 5+ actionnaires, ambition Bourse",
        "lien_officiel": "https://www.registrecommerce.ma",
        "procedure_maa": None,
    },
}

_PROFILE_QUESTIONS: list[dict] = [
    {
        "key":   "nb_associes",
        "label": (
            "Combien de personnes vont fonder cette entreprise ? "
            "(répondez par un chiffre : 1, 2, 5…)"
        ),
    },
    {
        "key":   "ca_previsionnel",
        "label": (
            "Quel est votre chiffre d'affaires annuel prévisionnel en MAD ? "
            "(ex: 200000 pour 200 000 MAD)"
        ),
    },
    {
        "key":   "type_activite",
        "label": (
            "Quel est le type d'activité principal ? "
            "(service / commerce / artisanat / industrie)"
        ),
    },
    {
        "key":   "capital_disponible",
        "label": (
            "Quel montant de capital pouvez-vous investir au départ en MAD ? "
            "(ex: 10000 pour 10 000 MAD)"
        ),
    },
]

_ACTIVITY_ALIASES: dict[str, tuple[str, ...]] = {
    "service":   ("service", "prestation", "conseil", "consulting", "freelance", "it", "tech", "logiciel", "digital"),
    "commerce":  ("commerce", "vente", "negoce", "e-commerce", "ecommerce", "distribution", "boutique", "achat"),
    "artisanat": ("artisan", "artisanat", "metier"),
    "industrie": ("industr", "fabrication", "production", "usine"),
}


class Recommender:

    def __init__(self):
        self.collected: dict[str, str] = {}
        self.result:    dict | None    = None

    # ------------------------------------------------------------------
    # Question flow
    # ------------------------------------------------------------------

    def get_next_question(self) -> tuple[str, str] | None:
        for q in _PROFILE_QUESTIONS:
            if q["key"] not in self.collected:
                return q["key"], q["label"]
        return None

    def validate_answer(self, key: str, value: str) -> tuple[bool, str | None]:
        raw = value.strip()
        if not raw:
            return False, "Merci d'indiquer une réponse pour continuer."
        if key == "nb_associes":
            parsed = self._try_parse_int(raw)
            if parsed is None or parsed < 1:
                return False, "Indiquez un nombre entier d'associés d'au moins 1 (ex: `1`, `2`, `5`)."
        elif key in ("ca_previsionnel", "capital_disponible"):
            parsed = self._try_parse_float(raw)
            if parsed is None or parsed < 0:
                return False, "Indiquez un montant en MAD (ex: `200000`, `200k`, `0`)."
        elif key == "type_activite":
            if len(raw) < 2:
                return False, "Précisez votre type d'activité (service, commerce, artisanat ou industrie)."
        return True, None

    def record(self, key: str, value: str):
        self.collected[key] = value.strip()

    def is_profile_complete(self) -> bool:
        return all(q["key"] in self.collected for q in _PROFILE_QUESTIONS)

    # ------------------------------------------------------------------
    # Decision tree
    # ------------------------------------------------------------------

    def analyze(self) -> dict:
        nb       = self._parse_int(self.collected.get("nb_associes",      "1"))
        ca       = self._parse_float(self.collected.get("ca_previsionnel",  "0"))
        capital  = self._parse_float(self.collected.get("capital_disponible", "0"))
        activite = self._normalize_activity(self.collected.get("type_activite", "service"))

        if nb <= 1:
            if activite in ("service", "artisanat") and ca <= 500_000:
                status_id = "auto_entrepreneur"
            elif activite == "commerce" and ca <= 2_000_000:
                status_id = "auto_entrepreneur"
            else:
                status_id = "sarl_au"
        elif nb >= 5 and capital >= 300_000:
            status_id = "sa"
        elif nb >= 2:
            status_id = "sarl"
        else:
            status_id = "sarl_au"

        self.result = {
            "status_id":    status_id,
            "status_info":  LEGAL_STATUS_INFO[status_id],
            "procedure_id": LEGAL_STATUS_INFO[status_id]["procedure_maa"],
            "profile":      dict(self.collected),
        }
        return self.result

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------

    def format_recommendation(self) -> str:
        if not self.result:
            self.analyze()
        info = self.result["status_info"]
        lines = [
            f"Statut recommandé : {info['nom']}",
            "",
            f"{info['description']}",
            "",
            "Avantages :",
        ]
        for av in info["avantages"]:
            lines.append(f"  + {av}")
        lines += ["", "Points à noter :"]
        for inc in info["inconvenients"]:
            lines.append(f"  - {inc}")
        lines += [
            "",
            f"Idéal pour : {info['ideal_pour']}",
            f"Lien officiel : {info['lien_officiel']}",
        ]
        if self.result["procedure_id"]:
            lines.append(
                "\nMAA peut vous guider pas-à-pas dans cette procédure. "
                "Souhaitez-vous commencer ?"
            )
        else:
            lines.append(
                "\nCe statut sera disponible dans une prochaine version de MAA. "
                "En attendant, consultez le lien officiel ci-dessus."
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _strip_accents(text: str) -> str:
        return unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()

    @classmethod
    def _normalize_activity(cls, value: str) -> str:
        norm = cls._strip_accents(value)
        for canonical, keywords in _ACTIVITY_ALIASES.items():
            if any(kw in norm for kw in keywords):
                return canonical
        return norm.strip() or "service"

    @staticmethod
    def _try_parse_int(value: str) -> int | None:
        cleaned = re.sub(r"(?<=\d)\s+(?=\d)", "", str(value))
        match = re.search(r"\d+", cleaned)
        return int(match.group()) if match else None

    @classmethod
    def _parse_int(cls, value: str) -> int:
        parsed = cls._try_parse_int(value)
        return parsed if parsed is not None else 1

    @staticmethod
    def _try_parse_float(value: str) -> float | None:
        text = str(value).lower().strip()
        text = re.sub(r"(?<=\d)[\s\u00a0]+(?=\d)", "", text)
        match = re.search(r"(\d+(?:[.,]\d+)?)\s*(k|m|millions?|mille)?", text)
        if not match:
            return None
        num = float(match.group(1).replace(",", "."))
        suffix = (match.group(2) or "").lower()
        if suffix in ("k", "mille"):
            num *= 1_000
        elif suffix.startswith("m"):
            num *= 1_000_000
        return num

    @classmethod
    def _parse_float(cls, value: str) -> float:
        parsed = cls._try_parse_float(value)
        return parsed if parsed is not None else 0.0

    def reset(self):
        self.__init__()
