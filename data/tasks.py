"""
Bug Triage Environment — embedded task dataset and graders.

All data is inline (no external downloads). Three graders:
  grade_severity    — deterministic exact/adjacent match
  grade_root_cause  — deterministic component + keyword overlap
  grade_patch       — sandboxed exec() against assertion list
"""

import ast
import textwrap
from typing import Optional

# ---------------------------------------------------------------------------
# Task 0: Severity classification dataset (8 samples)
# ---------------------------------------------------------------------------

SEVERITY_TASKS = [
    {
        "bug_report": (
            "NullPointerException thrown in UserAuthService.login() when the "
            "email field is empty. Affects all users on the login page. "
            "Production environment. 100% crash rate on empty email submissions."
        ),
        "severity": "critical",
    },
    {
        "bug_report": (
            "The export to CSV button on the reports page silently fails when "
            "the dataset contains more than 10,000 rows. No error message shown. "
            "Workaround: filter data before exporting."
        ),
        "severity": "high",
    },
    {
        "bug_report": (
            "Date picker in the settings panel shows month names in English even "
            "when the UI language is set to French or German. All other UI text "
            "is correctly localized."
        ),
        "severity": "medium",
    },
    {
        "bug_report": (
            "The tooltip for the 'Archive' button reads 'Delete permanently' but "
            "the action only archives the item. Misleading but harmless."
        ),
        "severity": "low",
    },
    {
        "bug_report": (
            "Database connection pool exhaustion under peak load. Service returns "
            "500 errors to all users after ~2 minutes of high traffic. Requires "
            "server restart to recover. Happens every Friday evening."
        ),
        "severity": "critical",
    },
    {
        "bug_report": (
            "Password reset email delivery delayed by 5-10 minutes during peak "
            "hours. Users are confused but eventually receive the email."
        ),
        "severity": "medium",
    },
    {
        "bug_report": (
            "File upload fails with a 413 error for files larger than 5 MB. "
            "The documented limit is 50 MB. No workaround exists."
        ),
        "severity": "high",
    },
    {
        "bug_report": (
            "Footer copyright year still shows 2023 instead of 2025 on the "
            "about page."
        ),
        "severity": "low",
    },
]

# ---------------------------------------------------------------------------
# Task 1: Root cause identification dataset (3 samples)
# ---------------------------------------------------------------------------

ROOT_CAUSE_TASKS = [
    {
        "bug_report": (
            "Users report that the shopping cart total sometimes shows $0 after "
            "adding items. Refreshing the page fixes it. Happens ~1 in 20 times."
        ),
        "stack_trace": textwrap.dedent("""\
            Traceback (most recent call last):
              File "cart/views.py", line 45, in get_cart_total
                total = sum(item.price * item.qty for item in self.items)
              File "cart/models.py", line 12, in price
                return self._cache.get('price') or self.fetch_price()
            AttributeError: 'NoneType' object has no attribute 'get'
            Session ID: abc123  Cache backend: Redis"""),
        "component": "cart",
        "cause": (
            "Redis cache returns None on a miss instead of an empty dict, "
            "causing AttributeError in the price property."
        ),
    },
    {
        "bug_report": (
            "Authentication tokens expire immediately after issuance in some "
            "regions. Users in UTC+5:30 and UTC+8 cannot stay logged in."
        ),
        "stack_trace": textwrap.dedent("""\
            Traceback (most recent call last):
              File "auth/middleware.py", line 78, in validate_token
                if token.expires_at < datetime.now():
              File "auth/token.py", line 33, in expires_at
                return self.issued_at + timedelta(hours=self.ttl_hours)
            ValueError: Token issued_at is timezone-naive but server expects UTC"""),
        "component": "auth",
        "cause": (
            "Token issued_at timestamp is timezone-naive; comparison with "
            "datetime.now() produces incorrect expiry in non-UTC regions."
        ),
    },
    {
        "bug_report": (
            "Bulk email send fails silently for batches over 500 recipients. "
            "Emails to the first 500 are sent; the rest are dropped without error."
        ),
        "stack_trace": textwrap.dedent("""\
            Traceback (most recent call last):
              File "notifications/email.py", line 102, in send_bulk
                self.smtp_client.sendmail(sender, recipients, msg)
              File "smtplib.py", line 867, in sendmail
                raise SMTPRecipientsRefused(senderrs)
            smtplib.SMTPRecipientsRefused: {501: b'Too many recipients'}
            Exception silently caught at notifications/email.py line 105"""),
        "component": "notifications",
        "cause": (
            "SMTP raises SMTPRecipientsRefused for batches > 500 but the "
            "exception is silently swallowed, causing silent data loss."
        ),
    },
]

# ---------------------------------------------------------------------------
# Task 2: Patch validation dataset (2 samples)
# ---------------------------------------------------------------------------

PATCH_TASKS = [
    {
        "bug_report": (
            "calculate_discount() returns incorrect results when both a percentage "
            "discount and a fixed coupon are applied together. The fixed coupon "
            "is applied before the percentage, causing over-discount."
        ),
        "stack_trace": "No exception — silent wrong result.",
        "code_snippet": textwrap.dedent("""\
            def calculate_discount(price: float, pct: float, coupon: float) -> float:
                \"\"\"
                Apply percentage discount then fixed coupon to a price.
                pct: percentage as 0-100 (e.g. 10 means 10% off)
                coupon: fixed amount off (e.g. 5.0 means $5 off)
                Returns final price, minimum 0.
                \"\"\"
                discounted = price - coupon          # BUG: coupon applied first
                discounted = discounted * (1 - pct / 100)
                return max(0.0, discounted)
            """),
        "test_cases": textwrap.dedent("""\
            assert abs(calculate_discount(100.0, 10, 5.0) - 85.0) < 0.01
            assert abs(calculate_discount(50.0, 0, 10.0) - 40.0) < 0.01
            assert abs(calculate_discount(20.0, 50, 0.0) - 10.0) < 0.01
            assert calculate_discount(5.0, 10, 10.0) == 0.0
            assert abs(calculate_discount(200.0, 20, 15.0) - 145.0) < 0.01
            """),
        "fixed_function": textwrap.dedent("""\
            def calculate_discount(price: float, pct: float, coupon: float) -> float:
                discounted = price * (1 - pct / 100)
                discounted = discounted - coupon
                return max(0.0, discounted)
            """),
    },
    {
        "bug_report": (
            "flatten_list() raises RecursionError on deeply nested lists (depth > 50) "
            "and returns wrong results for mixed-type lists containing strings."
        ),
        "stack_trace": textwrap.dedent("""\
            RecursionError: maximum recursion depth exceeded
              File "utils.py", line 8, in flatten_list
                result.extend(flatten_list(item))"""),
        "code_snippet": textwrap.dedent("""\
            def flatten_list(lst):
                \"\"\"Flatten an arbitrarily nested list into a flat list.\"\"\"
                result = []
                for item in lst:
                    if isinstance(item, list):
                        result.extend(flatten_list(item))  # BUG: recursive, no depth limit
                    else:
                        result.append(item)
                return result
            """),
        "test_cases": textwrap.dedent("""\
            assert flatten_list([1, [2, [3, [4]]]]) == [1, 2, 3, 4]
            assert flatten_list(["a", ["b", "c"]]) == ["a", "b", "c"]
            assert flatten_list([]) == []
            assert flatten_list([[1, 2], [3, [4, 5]]]) == [1, 2, 3, 4, 5]
            assert flatten_list([1, "hello", [2, "world"]]) == [1, "hello", 2, "world"]
            """),
        "fixed_function": textwrap.dedent("""\
            def flatten_list(lst):
                result = []
                stack = list(lst)
                while stack:
                    item = stack.pop(0)
                    if isinstance(item, list):
                        stack = list(item) + stack
                    else:
                        result.append(item)
                return result
            """),
    },
]

# ---------------------------------------------------------------------------
# Severity adjacency table for partial credit
# ---------------------------------------------------------------------------

_SEVERITY_ADJ: dict[str, dict[str, float]] = {
    "critical": {"critical": 1.0, "high": 0.5, "medium": 0.0, "low": 0.0},
    "high":     {"critical": 0.5, "high": 1.0, "medium": 0.5, "low": 0.0},
    "medium":   {"critical": 0.0, "high": 0.5, "medium": 1.0, "low": 0.5},
    "low":      {"critical": 0.0, "high": 0.0, "medium": 0.5, "low": 1.0},
}

_VALID_SEVERITIES = set(_SEVERITY_ADJ.keys())


# ---------------------------------------------------------------------------
# Grader: Task 0
# ---------------------------------------------------------------------------

def grade_severity(predicted: Optional[str], ground_truth: str) -> tuple[float, str]:
    """
    Deterministic grader for severity_classification.
    Returns (score in [0.0,1.0], feedback string).
    """
    if not predicted or not predicted.strip():
        return 0.0, "No severity provided. Submit {\"severity\": \"critical|high|medium|low\"}."

    p = predicted.lower().strip()
    if p not in _VALID_SEVERITIES:
        return 0.0, (
            f"Invalid severity '{p}'. Must be one of: critical, high, medium, low."
        )

    score = _SEVERITY_ADJ[ground_truth][p]
    if score == 1.0:
        msg = f"Correct! '{p}' matches ground truth '{ground_truth}'."
    elif score == 0.5:
        msg = (
            f"Partially correct. Predicted '{p}', ground truth is '{ground_truth}'. "
            "Adjacent severity — off by one level. +0.5"
        )
    else:
        msg = f"Incorrect. Predicted '{p}', ground truth is '{ground_truth}'. +0.0"

    return score, msg


# ---------------------------------------------------------------------------
# Grader: Task 1
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "when",
    "which", "into", "does", "instead", "causing", "because", "there",
    "than", "then", "over", "more", "each", "being", "have",
})


def _keywords(text: str) -> set[str]:
    """Extract meaningful lowercase words (>3 chars, not stopwords)."""
    return {
        w.lower().strip(".,;:()\"'")
        for w in text.split()
        if len(w) > 3 and w.lower().strip(".,;:()\"'") not in _STOPWORDS
    }


def grade_root_cause(
    predicted_component: Optional[str],
    predicted_cause: Optional[str],
    ground_component: str,
    ground_cause: str,
) -> tuple[float, str]:
    """
    Grader for root_cause_identification.
    Component exact match = 0.5 (deterministic).
    Cause quality = 0.0–0.5 (keyword overlap heuristic).
    Total max = 1.0.
    """
    parts: list[str] = []
    score = 0.0

    # Component (0.5)
    pred_comp = (predicted_component or "").lower().strip()
    if pred_comp == ground_component.lower().strip():
        score += 0.5
        parts.append(f"Component '{ground_component}': correct. +0.50")
    else:
        parts.append(
            f"Component wrong. Predicted '{pred_comp}', "
            f"expected '{ground_component}'. +0.00"
        )

    # Cause (0.0–0.5) via keyword overlap
    if predicted_cause and predicted_cause.strip():
        ground_kw = _keywords(ground_cause)
        pred_kw   = _keywords(predicted_cause)
        overlap   = ground_kw & pred_kw
        denom     = max(len(ground_kw), 1)
        cause_score = round(min(0.5, 0.5 * len(overlap) / denom), 3)
        score += cause_score
        parts.append(
            f"Cause: {len(overlap)}/{denom} key terms matched. "
            f"+{cause_score:.2f}"
        )
    else:
        parts.append("No cause provided. +0.00")

    return round(score, 3), " | ".join(parts)


# ---------------------------------------------------------------------------
# Grader: Task 2
# ---------------------------------------------------------------------------

_SAFE_BUILTINS: dict = {
    "__builtins__": {
        "abs": abs, "max": max, "min": min, "sum": sum,
        "len": len, "range": range, "list": list, "tuple": tuple,
        "dict": dict, "set": set, "isinstance": isinstance,
        "int": int, "float": float, "str": str, "bool": bool,
        "print": print, "enumerate": enumerate, "zip": zip,
        "sorted": sorted, "reversed": reversed, "any": any, "all": all,
        "round": round, "repr": repr,
    }
}


def _get_func_name(code: str) -> Optional[str]:
    """Extract first function name from code using AST parsing."""
    try:
        tree = ast.parse(textwrap.dedent(code))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                return node.name
    except Exception:
        pass
    return None


def grade_patch(patch_code: Optional[str], task: dict) -> tuple[float, str]:
    """
    Grader for patch_validation.
    Executes patched function in a restricted sandbox against test assertions.
    Returns (tests_passed / total_tests, feedback string).
    """
    if not patch_code or not patch_code.strip():
        return 0.0, "No patch provided. Submit {\"patch\": \"<fixed function code>\"}."

    func_name = _get_func_name(task["code_snippet"])
    if not func_name:
        return 0.0, "Could not detect function name from the original snippet."

    test_lines = [
        ln.strip()
        for ln in task["test_cases"].strip().splitlines()
        if ln.strip().startswith("assert")
    ]
    if not test_lines:
        return 0.0, "No test assertions found in task definition."

    # Build sandbox — fresh copy for each call
    import copy
    sandbox = copy.deepcopy(_SAFE_BUILTINS)

    # Inject patched function
    try:
        exec(compile(textwrap.dedent(patch_code), "<patch>", "exec"), sandbox)  # noqa: S102
    except SyntaxError as e:
        return 0.0, f"SyntaxError in patch: {e}"
    except Exception as e:
        return 0.0, f"Patch execution error: {e}"

    if func_name not in sandbox:
        return 0.0, (
            f"Function '{func_name}' not found after executing patch. "
            "Keep the same function name as the original."
        )

    passed = 0
    lines_feedback: list[str] = []
    for i, assertion in enumerate(test_lines, 1):
        try:
            exec(compile(assertion, "<test>", "exec"), sandbox)  # noqa: S102
            passed += 1
            lines_feedback.append(f"  Test {i}: PASS")
        except AssertionError:
            lines_feedback.append(f"  Test {i}: FAIL (assertion failed)")
        except Exception as e:
            lines_feedback.append(f"  Test {i}: ERROR — {e}")

    score = round(passed / len(test_lines), 3)
    summary = f"{passed}/{len(test_lines)} tests passed. Score: {score:.3f}"
    return score, summary + "\n" + "\n".join(lines_feedback)
