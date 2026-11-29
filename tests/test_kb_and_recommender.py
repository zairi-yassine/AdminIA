import json
from services.kb_loader import KBLoader
from services.recommender import Recommender


def test_all_kb_procedures_load_and_have_verification_and_sources():
    loader = KBLoader()
    procs = loader.list_procedures()
    ids = {p["id"] for p in procs}
    assert {"sarl_au", "sarl", "auto_entrepreneur", "cnss", "ompic", "dgi", "rc"} <= ids

    for pid in ids:
        proc = loader.load_procedure(pid)
        assert proc["id"] == pid
        assert proc.get("derniere_verification")
        assert loader.get_sources(proc)


def test_kb_intent_detection_covers_new_and_existing_procedures():
    loader = KBLoader()
    assert loader.detect_intent("Je veux créer une SARL AU") == "sarl_au"
    assert loader.detect_intent("Je veux devenir auto-entrepreneur") == "auto_entrepreneur"
    assert loader.detect_intent("Nous voulons ouvrir une SARL à 3 associés") == "sarl"
    assert loader.detect_intent("Immatriculation CNSS employeur") == "cnss"
    assert loader.detect_intent("Déposer une marque à l'OMPIC") == "ompic"
    assert loader.detect_intent("Obtenir mon identifiant fiscal") == "dgi"
    assert loader.detect_intent("Inscription au registre de commerce") == "rc"
    assert loader.detect_intent("Je veux lancer une entreprise, quel statut choisir ?") == "recommandation"


def test_kb_fingerprint_changes_on_modification(tmp_path):
    p = tmp_path / "sample.json"
    p.write_text(json.dumps({"id": "sample", "titre": "Sample"}), encoding="utf-8")
    loader = KBLoader(kb_dir=str(tmp_path))
    fp1 = loader.get_kb_fingerprint()

    p.write_text(json.dumps({"id": "sample", "titre": "Sample v2"}), encoding="utf-8")
    fp2 = loader.get_kb_fingerprint()
    assert fp1 != fp2


def test_recommender_parsing_and_commerce_threshold():
    rec = Recommender()
    assert rec._parse_int("1 ou 2") == 1
    assert rec._parse_float("200k") == 200_000.0
    assert rec._parse_float("1.5M") == 1_500_000.0

    rec.record("nb_associes", "1")
    rec.record("ca_previsionnel", "1.2M")
    rec.record("type_activite", "commerce de détail")
    rec.record("capital_disponible", "20000")
    res = rec.analyze()
    assert res["status_id"] == "auto_entrepreneur"
    assert res["procedure_id"] == "auto_entrepreneur"


def test_recommender_service_over_500k_recommends_sarl_au():
    rec = Recommender()
    rec.record("nb_associes", "1")
    rec.record("ca_previsionnel", "800k")
    rec.record("type_activite", "services informatiques")
    rec.record("capital_disponible", "10000")
    res = rec.analyze()
    assert res["status_id"] == "sarl_au"
    assert res["procedure_id"] == "sarl_au"


def test_recommender_multi_associates_and_validation():
    rec = Recommender()
    assert rec.validate_answer("nb_associes", "0")[0] is False
    assert rec.validate_answer("nb_associes", "3")[0] is True
    assert rec.validate_answer("ca_previsionnel", "abc")[0] is False
    assert rec.validate_answer("ca_previsionnel", "300k")[0] is True

    rec.record("nb_associes", "3")
    rec.record("ca_previsionnel", "1M")
    rec.record("type_activite", "service")
    rec.record("capital_disponible", "50000")
    assert rec.analyze()["status_id"] == "sarl"
    assert rec.analyze()["procedure_id"] == "sarl"

    rec.record("nb_associes", "5")
    rec.record("capital_disponible", "400k")
    assert rec.analyze()["status_id"] == "sa"
