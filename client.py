"""
Typed WebSocket client for the Bug Triage RL environment.

Usage (sync):
    from client import BugTriageEnv
    from models import BugTriageAction

    with BugTriageEnv(base_url="http://localhost:7860").sync() as env:
        obs = env.reset()
        print(obs.task_name)      # e.g. "severity_classification"
        print(obs.bug_report)

        result = env.step(BugTriageAction(severity="critical"))
        print(result.reward)      # 0.0 – 1.0
        print(result.observation.info)

Usage (from HF Hub):
    env = BugTriageEnv.from_hub("your-username/bug-triage-env")
    async with env:
        obs = await env.reset()
"""

from __future__ import annotations

import sys
import os

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from openenv.core.env_client import EnvClient
from openenv.core.client_types import StepResult

from models import BugTriageAction, BugTriageObservation


class BugTriageEnv(EnvClient[BugTriageAction, BugTriageObservation, dict]):
    """
    WebSocket client for the Bug Triage RL environment.

    Supports both sync (.sync() context manager) and async usage.
    Can connect to a locally running server or a Hugging Face Space.
    """

    def _step_payload(self, action: BugTriageAction) -> dict:
        """Serialize action to JSON dict, dropping None fields."""
        return action.model_dump(exclude_none=True)

    def _parse_result(self, data: dict) -> StepResult:
        """Deserialize WebSocket response into a typed StepResult."""
        obs_data = data.get("observation", data)
        obs = BugTriageObservation(**obs_data)
        return StepResult(
            observation=obs,
            reward=float(data.get("reward", obs.reward)),
            done=bool(data.get("done", obs.done)),
            info=data.get("info", {}),
        )

    def _parse_state(self, data: dict) -> dict:
        """Pass through state response as a plain dict."""
        return data
