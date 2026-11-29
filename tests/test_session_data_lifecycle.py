from data import db
from services.session_manager import SessionManager


def test_step_reopen_clears_completion_and_delete_erases_session_records(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "sessions.db")
    db.init_db()
    manager = SessionManager()

    session_id = manager.create_session()
    manager.save_agent_state(session_id, '{"answers": []}')
    manager.save_message(session_id, "user", "Rabat")
    manager.save_collected_info(session_id, 1, "ville", "Rabat")
    manager.upsert_step_progress(session_id, 1, "Profil", "in_progress")
    manager.upsert_step_progress(session_id, 1, "Profil", "done")
    manager.upsert_step_progress(session_id, 1, "Profil", "in_progress")

    progress = manager.get_steps_progress(session_id)
    assert progress[0]["status"] == "in_progress"
    assert progress[0]["completed_at"] is None

    manager.delete_session(session_id)

    assert manager.get_session(session_id) is None
    assert manager.get_messages(session_id) == []
    assert manager.get_collected_info(session_id) == []
    assert manager.get_steps_progress(session_id) == []
