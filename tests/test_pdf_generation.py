import chainlit as cl

import chainlit_app
from agent.planner import Planner
from tools.doc_gen import PDFGenerator


def test_completed_procedure_generates_pdf_and_chainlit_pdf_element_is_available():
    planner = Planner()
    planner.create_plan("sarl_au")
    while planner.current_step():
        step = planner.current_step()
        for key in step["infos_requises"]:
            planner.record_info(key, "Test")

    pdf_bytes = PDFGenerator().generate_summary(
        planner.procedure,
        {
            "nom_complet": "Yassine Zairi",
            "objet_social": (
                "Développement de solutions logicielles, conseil en transformation digitale, "
                "intégration de systèmes d'information et formation professionnelle au Maroc."
            ),
        },
        planner.plan,
        "session-test",
    )

    assert pdf_bytes.startswith(b"%PDF")
    assert isinstance(cl.Pdf, type)
    assert cl.Pdf.__name__ == "Pdf"


def test_in_progress_procedure_generates_partial_pdf_and_export_action_exists():
    planner = Planner()
    planner.create_plan("sarl_au")
    planner.record_info("nom_complet", "Yassine Zairi")

    assert not planner.is_complete()
    pdf_bytes = PDFGenerator().generate_summary(
        planner.procedure,
        {"nom_complet": "Yassine Zairi"},
        planner.plan,
        "partial-session",
    )

    assert pdf_bytes.startswith(b"%PDF")
    assert callable(chainlit_app.on_export_pdf)
