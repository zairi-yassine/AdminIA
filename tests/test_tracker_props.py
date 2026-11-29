from agent.context import ContextManager
from agent.planner import Planner
from chainlit_app import _build_tracker_props
from services.kb_loader import KBLoader


def test_tracker_props_follow_planner_progress_and_current_step():
    planner = Planner()
    planner.create_plan("sarl_au")
    ctx = ContextManager()
    ctx.update_info("nom_complet", "Yassine Zairi")
    agent = type(
        "TrackerAgent",
        (),
        {
            "planner": planner,
            "kb_loader": KBLoader(),
            "session_id": "session-code",
            "context": ctx,
            "_checked_docs": {"CIN copie certifiée"},
        },
    )()

    initial = _build_tracker_props(agent)
    assert initial["totalCount"] == 5
    assert initial["doneCount"] == 0
    assert initial["progress"] == 0
    assert initial["currentStep"]["id"] == 1
    assert initial["currentStep"]["description"]
    assert initial["checkedDocs"] == ["CIN copie certifiée"]
    assert initial["collectedInfo"] == {"nom_complet": "Yassine Zairi"}
    assert len(initial["allDocuments"]) == 5
    assert "organisme" in initial["steps"][0]

    for key in planner.current_step()["infos_requises"]:
        planner.record_info(key, "test")

    updated = _build_tracker_props(agent)
    assert updated["totalCount"] == 5
    assert updated["doneCount"] == 1
    assert updated["progress"] == 20
    assert updated["currentStep"]["id"] == 2
