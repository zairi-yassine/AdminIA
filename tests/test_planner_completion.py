from agent.planner import Planner, StepStatus


class StubKBLoader:
    def __init__(self, steps):
        self.steps = steps

    def load_procedure(self, procedure_id):
        return {"id": procedure_id, "etapes": self.steps}


def test_empty_final_step_is_completed_when_previous_step_finishes():
    planner = Planner(
        kb_loader=StubKBLoader([
            {"id": 1, "titre": "Profil", "infos_requises": ["nom"]},
            {"id": 2, "titre": "Dépôt", "infos_requises": []},
        ])
    )

    planner.create_plan("sample")
    planner.record_info("nom", "Yassine")

    assert planner.is_complete()
    assert [step["statut"] for step in planner.plan] == [
        StepStatus.DONE,
        StepStatus.DONE,
    ]


def test_empty_initial_steps_are_skipped():
    planner = Planner(
        kb_loader=StubKBLoader([
            {"id": 1, "titre": "Vérification", "infos_requises": []},
            {"id": 2, "titre": "Profil", "infos_requises": ["nom"]},
        ])
    )

    planner.create_plan("sample")

    assert planner.current_step()["id"] == 2
    assert planner.plan[0]["statut"] == StepStatus.DONE


def test_progress_increases_while_collecting_current_step_info():
    planner = Planner(
        kb_loader=StubKBLoader([
            {"id": 1, "titre": "Profil", "infos_requises": ["nom", "adresse"]},
            {"id": 2, "titre": "Capital", "infos_requises": ["capital"]},
        ])
    )

    planner.create_plan("sample")
    assert planner.progress() == 0

    planner.record_info("nom", "Yassine")
    assert planner.progress() == 0.25

    planner.record_info("adresse", "Rabat")
    assert planner.progress() == 0.5

    planner.record_info("capital", "10000")
    assert planner.progress() == 1