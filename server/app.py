"""
FastAPI application entry point for the Bug Triage OpenEnv environment.

Passing BugTriageEnvironment as a class (not instance) to create_app ensures
each WebSocket connection gets its own isolated environment instance.
"""

from __future__ import annotations

import sys
import os

# Ensure root package is on path when uvicorn starts from /app
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from openenv.core.env_server import create_app

from models import BugTriageAction, BugTriageObservation
from server.bug_triage_environment import BugTriageEnvironment

app = create_app(
    BugTriageEnvironment,   # class, not instance — enables per-session isolation
    BugTriageAction,
    BugTriageObservation,
    env_name="bug_triage_env",
)
