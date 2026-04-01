"""
Bug Triage Environment — Baseline Inference Script
====================================================
Required filename: inference.py (per hackathon spec)
Must be placed in the project root directory.

Runs a language model against all 3 tasks and reports reproducible scores.
Uses the OpenAI client as required by the hackathon spec.

Environment variables (required):
  API_BASE_URL  — LLM API endpoint  (e.g. https://api.openai.com/v1)
  MODEL_NAME    — model identifier   (e.g. gpt-4o-mini)
  HF_TOKEN      — API key / HF token

Runtime: well under 20 minutes on 2 vCPU / 8 GB RAM.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Optional

# Ensure local modules are importable
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from openai import OpenAI

from server.bug_triage_environment import BugTriageEnvironment
from models import BugTriageAction

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

API_BASE_URL: str = os.environ.get("API_BASE_URL", "https://api.openai.com/v1")
MODEL_NAME:   str = os.environ.get("MODEL_NAME", "gpt-4o-mini")
HF_TOKEN:     str = os.environ.get("HF_TOKEN", "")

MAX_TOKENS:  int   = 600
TEMPERATURE: float = 0.0

client = OpenAI(
    api_key=HF_TOKEN if HF_TOKEN else "dummy-key",
    base_url=API_BASE_URL,
)

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are an expert software engineer performing structured bug triage.

You will receive a task type and bug details. Respond ONLY with a valid JSON object.

For "severity_classification":
  {"severity": "critical"}   # must be: critical | high | medium | low

For "root_cause_identification":
  {"component": "auth", "cause": "One sentence describing the root cause."}

For "patch_validation":
  {"patch": "def function_name(...):\\n    # complete corrected function body\\n    return result"}

Rules:
- Return ONLY the JSON object. No markdown fences. No explanation.
- For patch: keep the exact same function name as the original.
- For patch: write the complete function, not just the changed line."""

# ---------------------------------------------------------------------------
# Core inference logic
# ---------------------------------------------------------------------------


def build_user_message(obs) -> str:
    """Build a clear, structured prompt from an observation."""
    parts = [
        f"Task: {obs.task_name}",
        f"Bug report:\n{obs.bug_report}",
    ]
    if obs.stack_trace:
        parts.append(f"Stack trace:\n{obs.stack_trace}")
    if obs.code_snippet:
        parts.append(f"Buggy code (fix this):\n{obs.code_snippet}")
    if obs.test_cases:
        parts.append(f"Your fix must pass these assertions:\n{obs.test_cases}")
    return "\n\n".join(parts)


def call_model(user_message: str) -> dict:
    """Call the LLM and parse its JSON response. Returns {} on any error."""
    try:
        completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_message},
            ],
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        raw = (completion.choices[0].message.content or "").strip()

        # Strip markdown fences if model ignores instructions
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(
                ln for ln in lines
                if not ln.strip().startswith("```")
            ).strip()

        return json.loads(raw)

    except json.JSONDecodeError as e:
        print(f"    [JSON parse error] {e} | Raw: {raw[:200]!r}")
        return {}
    except Exception as e:
        print(f"    [Model error] {e}")
        return {}


def run_task_episode(env: BugTriageEnvironment, target_task_id: int) -> float:
    """
    Advance env to the desired task_id, run one full episode, return reward.
    """
    obs = None
    for _ in range(9):          # at most 9 resets to hit each task_id
        obs = env.reset()
        if obs.task_id == target_task_id:
            break

    if obs is None or obs.task_id != target_task_id:
        print(f"    Could not reach task_id={target_task_id}")
        return 0.0

    print(f"    Task sample: {obs.bug_report[:80].strip()}...")

    user_message = build_user_message(obs)
    action_dict  = call_model(user_message)

    print(f"    Model output: {json.dumps(action_dict)[:120]}")

    try:
        action = BugTriageAction(**action_dict)
    except Exception as e:
        print(f"    [Action parse error] {e} — using empty action")
        action = BugTriageAction()

    result = env.step(action)
    print(f"    Reward: {result.reward:.3f}")
    print(f"    Feedback: {result.info[:180]}")
    return result.reward


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 62)
    print("  Bug Triage OpenEnv — Baseline Inference")
    print(f"  Model : {MODEL_NAME}")
    print(f"  API   : {API_BASE_URL}")
    print("=" * 62)

    task_names = [
        "severity_classification",
        "root_cause_identification",
        "patch_validation",
    ]

    env = BugTriageEnvironment()
    scores: list[float] = []

    for task_id in range(3):
        label = task_names[task_id]
        print(f"\n[Task {task_id}] {label}")
        t0 = time.time()
        score = run_task_episode(env, task_id)
        elapsed = time.time() - t0
        scores.append(score)
        print(f"    Time: {elapsed:.1f}s")

    average = sum(scores) / len(scores)

    print("\n" + "=" * 62)
    print("  BASELINE RESULTS")
    print("=" * 62)
    for i, (name, score) in enumerate(zip(task_names, scores)):
        bar = "█" * int(score * 30)
        print(f"  Task {i}  {score:.3f}  {bar:<30}  {name}")
    print(f"\n  Average: {average:.3f}")
    print("=" * 62)

    # Persist results for reproducibility checks
    results = {
        "model": MODEL_NAME,
        "api_base_url": API_BASE_URL,
        "scores": {name: score for name, score in zip(task_names, scores)},
        "average": average,
    }
    out_path = os.path.join(_ROOT, "baseline_scores.json")
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\n  Scores saved → {out_path}")


if __name__ == "__main__":
    main()
