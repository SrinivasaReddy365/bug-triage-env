"""
Unit tests for the Bug Triage RL Environment.

Covers:
  - All three graders (severity, root_cause, patch)
  - Environment lifecycle (reset, step, state, close)
  - OpenEnv spec compliance (reward range, done flag, step after done)
  - Full three-task smoke test

Run:  pytest tests/ -v
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from models import BugTriageAction, BugTriageObservation
from data.tasks import (
    SEVERITY_TASKS,
    ROOT_CAUSE_TASKS,
    PATCH_TASKS,
    grade_severity,
    grade_root_cause,
    grade_patch,
)
from server.bug_triage_environment import BugTriageEnvironment


# ===========================================================================
# Grader: severity_classification
# ===========================================================================

class TestSeverityGrader:

    def test_exact_critical(self):
        s, m = grade_severity("critical", "critical")
        assert s == 1.0 and "Correct" in m

    def test_exact_low(self):
        s, _ = grade_severity("low", "low")
        assert s == 1.0

    def test_adjacent_high_to_critical(self):
        s, m = grade_severity("high", "critical")
        assert s == 0.5 and "Partially" in m

    def test_adjacent_medium_to_low(self):
        s, _ = grade_severity("medium", "low")
        assert s == 0.5

    def test_two_apart_critical_medium(self):
        s, _ = grade_severity("medium", "critical")
        assert s == 0.0

    def test_far_wrong_low_critical(self):
        s, _ = grade_severity("low", "critical")
        assert s == 0.0

    def test_empty_string(self):
        s, m = grade_severity("", "high")
        assert s == 0.0 and "No severity" in m

    def test_none_input(self):
        s, m = grade_severity(None, "high")
        assert s == 0.0

    def test_invalid_label(self):
        s, m = grade_severity("urgent", "high")
        assert s == 0.0 and "Invalid" in m

    def test_case_insensitive(self):
        s, _ = grade_severity("CRITICAL", "critical")
        assert s == 1.0

    def test_whitespace_stripped(self):
        s, _ = grade_severity("  high  ", "high")
        assert s == 1.0

    def test_all_levels_in_range(self):
        for task in SEVERITY_TASKS:
            for level in ["critical", "high", "medium", "low"]:
                s, _ = grade_severity(level, task["severity"])
                assert 0.0 <= s <= 1.0


# ===========================================================================
# Grader: root_cause_identification
# ===========================================================================

class TestRootCauseGrader:

    def test_perfect_match_task0(self):
        t = ROOT_CAUSE_TASKS[0]
        s, _ = grade_root_cause(t["component"], t["cause"], t["component"], t["cause"])
        assert s >= 0.7, f"Perfect input should score >= 0.7, got {s}"

    def test_correct_component_wrong_cause(self):
        t = ROOT_CAUSE_TASKS[0]
        s, _ = grade_root_cause(t["component"], "nothing relevant", t["component"], t["cause"])
        assert 0.4 <= s <= 0.6, f"Component only should score ~0.5, got {s}"

    def test_wrong_component_good_cause(self):
        t = ROOT_CAUSE_TASKS[1]
        s, _ = grade_root_cause("wrong", t["cause"], t["component"], t["cause"])
        assert s < 0.5

    def test_empty_both(self):
        t = ROOT_CAUSE_TASKS[0]
        s, _ = grade_root_cause("", "", t["component"], t["cause"])
        assert s == 0.0

    def test_none_both(self):
        t = ROOT_CAUSE_TASKS[0]
        s, _ = grade_root_cause(None, None, t["component"], t["cause"])
        assert s == 0.0

    def test_score_in_range(self):
        for t in ROOT_CAUSE_TASKS:
            s, _ = grade_root_cause(t["component"], t["cause"], t["component"], t["cause"])
            assert 0.0 <= s <= 1.0

    def test_feedback_contains_component_info(self):
        t = ROOT_CAUSE_TASKS[0]
        _, msg = grade_root_cause(t["component"], t["cause"], t["component"], t["cause"])
        assert "Component" in msg


# ===========================================================================
# Grader: patch_validation
# ===========================================================================

class TestPatchGrader:

    def test_correct_patch_task0_scores_1(self):
        t = PATCH_TASKS[0]
        s, msg = grade_patch(t["fixed_function"], t)
        assert s == 1.0, f"Perfect patch should score 1.0, got {s}\n{msg}"

    def test_correct_patch_task1_scores_1(self):
        t = PATCH_TASKS[1]
        s, msg = grade_patch(t["fixed_function"], t)
        assert s == 1.0, f"Perfect patch should score 1.0, got {s}\n{msg}"

    def test_buggy_original_fails(self):
        t = PATCH_TASKS[0]
        s, _ = grade_patch(t["code_snippet"], t)
        assert s < 1.0, "Original buggy code must NOT pass all tests"

    def test_empty_patch(self):
        s, m = grade_patch("", PATCH_TASKS[0])
        assert s == 0.0 and "No patch" in m

    def test_none_patch(self):
        s, _ = grade_patch(None, PATCH_TASKS[0])
        assert s == 0.0

    def test_syntax_error(self):
        s, m = grade_patch("def broken(: invalid", PATCH_TASKS[0])
        assert s == 0.0 and ("SyntaxError" in m or "error" in m.lower())

    def test_partial_credit(self):
        # Fix logic but omit max(0.0) clamp — last test will fail
        partial = (
            "def calculate_discount(price: float, pct: float, coupon: float) -> float:\n"
            "    discounted = price * (1 - pct / 100)\n"
            "    return discounted - coupon\n"
        )
        s, _ = grade_patch(partial, PATCH_TASKS[0])
        assert 0.0 < s < 1.0, f"Partial fix should give partial credit, got {s}"

    def test_wrong_function_name(self):
        wrong_name = PATCH_TASKS[0]["fixed_function"].replace(
            "calculate_discount", "calc_disc"
        )
        s, m = grade_patch(wrong_name, PATCH_TASKS[0])
        assert s == 0.0 and "not found" in m.lower()

    def test_score_always_in_range(self):
        t = PATCH_TASKS[0]
        for code in ["", "garbage", t["code_snippet"], t["fixed_function"]]:
            s, _ = grade_patch(code, t)
            assert 0.0 <= s <= 1.0


# ===========================================================================
# Environment lifecycle
# ===========================================================================

class TestBugTriageEnvironment:

    def setup_method(self):
        self.env = BugTriageEnvironment()

    def test_reset_returns_observation(self):
        obs = self.env.reset()
        assert isinstance(obs, BugTriageObservation)
        assert obs.bug_report != ""

    def test_first_episode_is_task0(self):
        obs = self.env.reset()
        assert obs.task_id == 0
        assert obs.task_name == "severity_classification"

    def test_task_cycles_correctly(self):
        ids = [self.env.reset().task_id for _ in range(6)]
        assert ids == [0, 1, 2, 0, 1, 2]

    def test_reset_reward_zero_done_false(self):
        obs = self.env.reset()
        assert obs.reward == 0.0
        assert obs.done is False

    def test_step_returns_done_true(self):
        self.env.reset()
        result = self.env.step(BugTriageAction(severity="critical"))
        assert result.done is True

    def test_step_reward_in_range(self):
        self.env.reset()
        result = self.env.step(BugTriageAction(severity="high"))
        assert 0.0 <= result.reward <= 1.0

    def test_step_after_done_safe(self):
        self.env.reset()
        self.env.step(BugTriageAction(severity="high"))
        result = self.env.step(BugTriageAction(severity="low"))
        assert result.done is True  # still done, no crash

    def test_reset_clears_done_state(self):
        self.env.reset()
        self.env.step(BugTriageAction(severity="high"))
        obs = self.env.reset()
        assert obs.done is False

    def test_state_has_episode_id(self):
        self.env.reset()
        st = self.env.state
        assert hasattr(st, "episode_id")
        assert st.episode_id != ""

    def test_state_episode_id_changes_on_reset(self):
        self.env.reset()
        id1 = self.env.state.episode_id
        self.env.reset()
        id2 = self.env.state.episode_id
        assert id1 != id2

    def test_medium_task_has_stack_trace(self):
        obs = None
        for _ in range(3):
            obs = self.env.reset()
        assert obs.task_id == 1
        assert obs.stack_trace is not None and len(obs.stack_trace) > 0

    def test_hard_task_has_code_and_tests(self):
        obs = None
        for _ in range(6):
            obs = self.env.reset()
        assert obs.task_id == 2
        assert obs.code_snippet is not None
        assert obs.test_cases is not None

    def test_correct_severity_scores_1(self):
        obs = self.env.reset()
        assert obs.task_id == 0
        correct = SEVERITY_TASKS[0]["severity"]
        result = self.env.step(BugTriageAction(severity=correct))
        assert result.reward == 1.0

    def test_perfect_patch_scores_1(self):
        for _ in range(6):
            obs = self.env.reset()
        assert obs.task_id == 2
        result = self.env.step(BugTriageAction(patch=PATCH_TASKS[0]["fixed_function"]))
        assert result.reward == 1.0

    def test_info_not_empty_after_step(self):
        self.env.reset()
        result = self.env.step(BugTriageAction(severity="medium"))
        assert result.info != "" or result.observation.info != ""

    def test_close_does_not_crash(self):
        self.env.reset()
        self.env.close()  # should be a no-op

    def test_reset_accepts_seed_kwarg(self):
        obs = self.env.reset(seed=42)
        assert isinstance(obs, BugTriageObservation)

    def test_reset_accepts_episode_id_kwarg(self):
        obs = self.env.reset(episode_id="test-episode-001")
        assert self.env.state.episode_id == "test-episode-001"

    def test_supports_concurrent_sessions_flag(self):
        assert BugTriageEnvironment.SUPPORTS_CONCURRENT_SESSIONS is True


# ===========================================================================
# Smoke test: complete 3-task run
# ===========================================================================

def test_full_three_task_run():
    """End-to-end: run one episode of each task, verify invariants."""
    env = BugTriageEnvironment()

    # Task 0 — severity
    obs = env.reset()
    assert obs.task_id == 0 and not obs.done
    result = env.step(BugTriageAction(severity="high"))
    assert result.done and 0.0 <= result.reward <= 1.0

    # Task 1 — root cause
    obs = env.reset()
    assert obs.task_id == 1 and not obs.done
    result = env.step(BugTriageAction(component="cart", cause="Cache returns None."))
    assert result.done and 0.0 <= result.reward <= 1.0

    # Task 2 — patch
    obs = env.reset()
    assert obs.task_id == 2 and not obs.done
    result = env.step(BugTriageAction(patch=PATCH_TASKS[0]["fixed_function"]))
    assert result.done and 0.0 <= result.reward <= 1.0


def test_reward_range_all_tasks():
    """Reward must always be in [0.0, 1.0] regardless of action quality."""
    env = BugTriageEnvironment()
    bad_actions = [
        BugTriageAction(),                                      # empty
        BugTriageAction(severity="low"),                        # wrong severity
        BugTriageAction(component="wrong", cause="nothing"),    # wrong component
        BugTriageAction(patch="def f(): pass"),                 # broken patch
    ]
    for _ in range(3):
        env.reset()
        action = bad_actions[env._task_id]
        result = env.step(action)
        assert 0.0 <= result.reward <= 1.0, (
            f"Reward {result.reward} out of range for task {env._task_id}"
        )
