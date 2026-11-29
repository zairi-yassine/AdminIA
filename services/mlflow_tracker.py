import time

from mlflow.tracking import MlflowClient

EXPERIMENT_NAME = "maa_agent"
TRACKING_URI    = "sqlite:///data/mlflow.db"


class MLflowTracker:
    """Thread/session-isolated MLflow tracker using explicit run IDs via MlflowClient."""

    def __init__(self, tracking_uri: str = TRACKING_URI):
        self._tracking_uri  = tracking_uri
        self._client        = MlflowClient(tracking_uri=tracking_uri)
        self._experiment_id = self._ensure_experiment()
        self._run_id:  str | None   = None
        self._start:   float | None = None

    def _ensure_experiment(self) -> str:
        exp = self._client.get_experiment_by_name(EXPERIMENT_NAME)
        if exp is not None:
            return exp.experiment_id
        return self._client.create_experiment(EXPERIMENT_NAME)

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def start_session(
        self,
        session_id:   str,
        procedure_id: str | None = None,
        lang:         str        = "fr",
        llm_model:    str        = "llama3.2",
    ) -> str:
        run = self._client.create_run(
            experiment_id=self._experiment_id,
            run_name=f"session_{session_id[:8]}",
            tags={"session_id": session_id, "lang": lang},
        )
        self._run_id = run.info.run_id
        self._start  = time.time()

        self._client.log_param(self._run_id, "llm_model", llm_model)
        if procedure_id:
            self._client.log_param(self._run_id, "procedure_id", procedure_id)

        return self._run_id

    def end_session(self, completed: bool = False) -> None:
        if not self._run_id:
            return
        elapsed = time.time() - self._start if self._start else 0
        self._client.log_metric(self._run_id, "session_duration_s", round(elapsed, 3))
        self._client.log_metric(self._run_id, "session_completed",  int(completed))
        self._client.set_terminated(self._run_id, status="FINISHED")
        self._run_id = None
        self._start  = None

    # ------------------------------------------------------------------
    # Per-call metrics
    # ------------------------------------------------------------------

    def log_response(
        self,
        response_time_ms: float,
        intent:           str | None = None,
        step:             int        = 0,
    ) -> None:
        if not self._run_id:
            return
        self._client.log_metric(self._run_id, "response_time_ms", round(response_time_ms, 2), step=step)
        if intent:
            self._client.log_metric(
                self._run_id, "intent_detected", 1 if intent != "unknown" else 0, step=step
            )

    def log_progress(
        self,
        progress:    float,
        steps_done:  int,
        steps_total: int,
        step:        int = 0,
    ) -> None:
        if not self._run_id:
            return
        self._client.log_metric(self._run_id, "progress",    round(progress, 4), step=step)
        self._client.log_metric(self._run_id, "steps_done",  steps_done,         step=step)
        self._client.log_metric(self._run_id, "steps_total", steps_total,        step=step)

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def is_active(self) -> bool:
        return self._run_id is not None

    def run_id(self) -> str | None:
        return self._run_id
