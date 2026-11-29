from enum import Enum
from services.kb_loader import KBLoader


class StepStatus(Enum):
    PENDING     = "pending"
    IN_PROGRESS = "in_progress"
    DONE        = "done"
    BLOCKED     = "blocked"


class Planner:

    def __init__(self, kb_loader: KBLoader | None = None):
        self.kb_loader: KBLoader = kb_loader or KBLoader()
        self.plan: list[dict]    = []
        self.goal: str           = ""
        self.procedure: dict     = {}

    # ------------------------------------------------------------------
    # Plan creation
    # ------------------------------------------------------------------

    def create_plan(self, procedure_id: str) -> list[dict]:
        self.goal      = procedure_id
        self.procedure = self.kb_loader.load_procedure(procedure_id)
        etapes         = self.procedure.get("etapes", [])
        self.plan      = []
        for i, etape in enumerate(etapes):
            self.plan.append({
                **etape,
                "infos_collectees": {},
                "statut": StepStatus.IN_PROGRESS if i == 0 else StepStatus.PENDING,
            })
        if self.plan and not self.plan[0].get("infos_requises"):
            self.plan[0]["statut"] = StepStatus.DONE
            self._activate_next_step()
        return self.plan

    # ------------------------------------------------------------------
    # Step navigation
    # ------------------------------------------------------------------

    def current_step(self) -> dict | None:
        for step in self.plan:
            if step["statut"] == StepStatus.IN_PROGRESS:
                return step
        return None

    def missing_info(self) -> str | None:
        step = self.current_step()
        if not step:
            return None
        for info in step["infos_requises"]:
            if info not in step["infos_collectees"]:
                return info
        return None

    def missing_info_label(self) -> str | None:
        step = self.current_step()
        if not step:
            return None
        missing = self.missing_info()
        if not missing:
            return None
        labels = step.get("labels_infos", {})
        return labels.get(missing, missing.replace("_", " ").title())

    def record_info(self, key: str, value: str):
        step = self.current_step()
        if not step:
            return
        step["infos_collectees"][key] = value
        if self._is_step_complete(step):
            step["statut"] = StepStatus.DONE
            self._activate_next_step()

    def remove_info(self, step_id: int, key: str) -> bool:
        target = next((s for s in self.plan if s["id"] == step_id), None)
        if not target or key not in target["infos_collectees"]:
            return False
        del target["infos_collectees"][key]
        reached = False
        for step in self.plan:
            if step is target:
                step["statut"] = StepStatus.IN_PROGRESS
                reached = True
            elif reached:
                step["statut"] = StepStatus.PENDING
        return True

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def export_state(self) -> dict:
        return {
            "goal": self.goal,
            "steps": [
                {
                    "id": s["id"],
                    "statut": s["statut"].value,
                    "infos_collectees": dict(s["infos_collectees"]),
                }
                for s in self.plan
            ],
        }

    def restore_state(self, state: dict):
        if not state.get("goal"):
            return
        self.create_plan(state["goal"])
        saved = {s["id"]: s for s in state.get("steps", [])}
        for step in self.plan:
            if step["id"] in saved:
                step["statut"] = StepStatus(saved[step["id"]]["statut"])
                step["infos_collectees"] = dict(saved[step["id"]]["infos_collectees"])

    # ------------------------------------------------------------------
    # Progress & completion
    # ------------------------------------------------------------------

    def _is_step_complete(self, step: dict) -> bool:
        return all(
            info in step["infos_collectees"]
            for info in step["infos_requises"]
        )

    def _activate_next_step(self):
        for step in self.plan:
            if step["statut"] == StepStatus.PENDING:
                if not step.get("infos_requises"):
                    step["statut"] = StepStatus.DONE
                    continue
                step["statut"] = StepStatus.IN_PROGRESS
                return

    def progress(self) -> float:
        if not self.plan:
            return 0.0
        done = sum(1 for s in self.plan if s["statut"] == StepStatus.DONE)
        current = self.current_step()
        if current:
            required = current.get("infos_requises", [])
            if required:
                collected = sum(
                    1 for info in required
                    if info in current.get("infos_collectees", {})
                )
                done += collected / len(required)
        return min(done / len(self.plan), 1.0)

    def is_complete(self) -> bool:
        return bool(self.plan) and all(
            s["statut"] == StepStatus.DONE for s in self.plan
        )

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    def plan_summary(self) -> str:
        if not self.plan:
            return "Aucun plan en cours."
        proc_title = self.procedure.get("titre", self.goal)
        lines = [f"Procédure : {proc_title}", "Étapes :"]
        icons = {
            StepStatus.IN_PROGRESS: "▶",
            StepStatus.DONE:        "✓",
            StepStatus.PENDING:     "○",
            StepStatus.BLOCKED:     "✗",
        }
        for s in self.plan:
            icon = icons.get(s["statut"], "?")
            lines.append(f"  {icon} {s['id']}. {s['titre']} [{s['organisme']}]")
        return "\n".join(lines)

    def get_current_step_docs(self) -> list[str]:
        step = self.current_step()
        return step.get("docs_requis", []) if step else []

    def get_total_fees(self) -> int:
        return sum(s.get("frais", 0) for s in self.plan)
