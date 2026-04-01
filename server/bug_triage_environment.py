"""
Bug Triage RL Environment — core server logic.

Conforms to OpenEnv Core API:
  - reset(seed=None, episode_id=None, **kwargs) → BugTriageObservation
  - step(action, timeout_s=None, **kwargs)      → BugTriageObservation
  - state property                               → State
  - SUPPORTS_CONCURRENT_SESSIONS = True          (each WS gets own instance)

Episode structure: single-step. Agent receives one task, submits one action,
episode ends with reward in [0.0, 1.0].

Task cycling across episodes (deterministic):
  Episode 1 → Task 0 (easy:   severity_classification)
  Episode 2 → Task 1 (medium: root_cause_identification)
  Episode 3 → Task 2 (hard:   patch_validation)
  Episode 4 → Task 0 ...
"""

from __future__ import annotations

import sys
import os
from uuid import uuid4
from typing import Any, Optional

# Make sure top-level package is importable when run from inside Docker
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from openenv.core.env_server.interfaces import Environment
from openenv.core.env_server.types import State

from models import BugTriageAction, BugTriageObservation
from data.tasks import (
    SEVERITY_TASKS,
    ROOT_CAUSE_TASKS,
    PATCH_TASKS,
    grade_severity,
    grade_root_cause,
    grade_patch,
)

_TASK_NAMES = [
    "severity_classification",
    "root_cause_identification",
    "patch_validation",
]

_TASK_POOLS = [SEVERITY_TASKS, ROOT_CAUSE_TASKS, PATCH_TASKS]


class BugTriageEnvironment(Environment):
    """
    OpenEnv environment for software bug triage.

    Each WebSocket session gets its own instance (SUPPORTS_CONCURRENT_SESSIONS=True).
    """

    SUPPORTS_CONCURRENT_SESSIONS: bool = True

    def __init__(self) -> None:
        super().__init__()
        self._episode_count: int = 0
        self._task_id: int = 0
        self._task_index: int = 0
        self._current_task: dict = {}
        self._done: bool = True  # force reset() before first step()
        self._step_count: int = 0
        self._episode_id: str = str(uuid4())

    # ------------------------------------------------------------------
    # OpenEnv required interface
    # ------------------------------------------------------------------

    def reset(
        self,
        seed: Optional[int] = None,
        episode_id: Optional[str] = None,
        **kwargs: Any,
    ) -> BugTriageObservation:
        """Start a new episode and return the initial observation."""
        self._episode_count += 1
        self._episode_id = episode_id or str(uuid4())
        self._step_count = 0
        self._done = False

        # Cycle tasks: 0 → 1 → 2 → 0 → ...
        self._task_id = (self._episode_count - 1) % 3

        # Cycle through samples within each task pool
        pool = _TASK_POOLS[self._task_id]
        self._task_index = ((self._episode_count - 1) // 3) % len(pool)
        self._current_task = pool[self._task_index]

        return self._build_obs(reward=0.0, done=False, info="Episode started. Submit your action.")

    def step(
        self,
        action: BugTriageAction,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> BugTriageObservation:
        """Grade the agent's action and return the terminal observation."""
        if self._done:
            return self._build_obs(
                reward=0.0,
                done=True,
                info="Episode is already done. Call reset() to start a new episode.",
            )

        self._step_count += 1

        if self._task_id == 0:
            score, feedback = grade_severity(
                action.severity,
                self._current_task["severity"],
            )
        elif self._task_id == 1:
            score, feedback = grade_root_cause(
                action.component,
                action.cause,
                self._current_task["component"],
                self._current_task["cause"],
            )
        else:
            score, feedback = grade_patch(
                action.patch,
                self._current_task,
            )

        self._done = True
        return self._build_obs(reward=score, done=True, info=feedback)

    @property
    def state(self) -> State:
        """Return lightweight episode metadata."""
        return State(
            episode_id=self._episode_id,
            step_count=self._step_count,
        )

    def close(self) -> None:
        """Clean up (no external resources to release)."""
        pass

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_obs(self, reward: float, done: bool, info: str) -> BugTriageObservation:
        task = self._current_task
        return BugTriageObservation(
            # Required by Observation base
            reward=reward,
            done=done,
            # Task-specific fields
            task_id=self._task_id,
            task_name=_TASK_NAMES[self._task_id],
            bug_report=task.get("bug_report", ""),
            stack_trace=task.get("stack_trace"),
            code_snippet=task.get("code_snippet"),
            test_cases=task.get("test_cases"),
            step_count=self._step_count,
            info=info,
        )
