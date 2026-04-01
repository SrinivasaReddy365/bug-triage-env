"""
Pydantic models for the Bug Triage RL Environment.

Key design decisions aligned with OpenEnv Core API:
- Action base has model_config extra='forbid', so all fields must have defaults
  (we use Optional[...] = None for task-specific fields).
- Observation extends the base Observation class which already carries
  done: bool and reward: float — we add our task-specific fields on top.
- All fields are typed and documented for openenv validate compliance.
"""

from typing import Optional, Literal
from pydantic import Field
from openenv.core.env_server.types import Action, Observation


class BugTriageAction(Action):
    """
    Agent action for bug triage tasks.

    Only fill the fields relevant to the active task:
      Task 0 (severity_classification)  → severity
      Task 1 (root_cause_identification) → component + cause
      Task 2 (patch_validation)          → patch
    """

    # Task 0
    severity: Optional[Literal["critical", "high", "medium", "low"]] = Field(
        default=None,
        description="Severity level for Task 0 (severity_classification).",
    )

    # Task 1
    component: Optional[str] = Field(
        default=None,
        description="Software module responsible for the bug (Task 1).",
    )
    cause: Optional[str] = Field(
        default=None,
        description="One-sentence root cause explanation (Task 1).",
    )

    # Task 2
    patch: Optional[str] = Field(
        default=None,
        description="Complete corrected Python function body (Task 2).",
    )


class BugTriageObservation(Observation):
    """
    Agent observation for bug triage tasks.

    Inherits done: bool and reward: float from the Observation base class.
    All extra fields describe the current bug task.
    """

    task_id: int = Field(
        default=0,
        description="Active task index: 0=easy, 1=medium, 2=hard.",
    )
    task_name: str = Field(
        default="",
        description="Human-readable task name.",
    )
    bug_report: str = Field(
        default="",
        description="Bug description text presented to the agent.",
    )
    stack_trace: Optional[str] = Field(
        default=None,
        description="Stack trace string (provided for Tasks 1 and 2).",
    )
    code_snippet: Optional[str] = Field(
        default=None,
        description="Buggy Python function to fix (Task 2 only).",
    )
    test_cases: Optional[str] = Field(
        default=None,
        description="Test assertions the patch must pass (Task 2 only).",
    )
    step_count: int = Field(
        default=0,
        description="Number of steps taken in this episode.",
    )
    info: str = Field(
        default="",
        description="Grader feedback message returned after step().",
    )
