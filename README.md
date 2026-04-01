---
title: Bug Triage RL Environment
emoji: 🐛
colorFrom: red
colorTo: purple
sdk: docker
pinned: false
license: bsd-3-clause
tags:
  - openenv
  - reinforcement-learning
  - bug-triage
  - agents
  - productivity
  - workflow
app_port: 7860
---

# Bug Triage RL Environment

An [OpenEnv](https://github.com/meta-pytorch/OpenEnv)-compatible reinforcement learning environment where an AI agent learns to triage software bugs — classifying severity, identifying root causes, and writing code patches.

Built for the **OpenEnv Hackathon 2026** (Meta × Hugging Face × Scaler).

---

## Why This Environment?

Every software team triages bugs daily. It requires reading reports, stack traces, and code — then making precise decisions. This environment models three escalating levels of that skill with no external downloads or API keys required to run.

| Difficulty | Task | Agent must |
|---|---|---|
| Easy | `severity_classification` | Classify bug as `critical / high / medium / low` |
| Medium | `root_cause_identification` | Name the component + one-line cause from stack trace |
| Hard | `patch_validation` | Write a fixed Python function that passes all tests |

---

## Quick Start

### Local (no Docker)

```bash
pip install openenv-core fastapi uvicorn pydantic openai
uvicorn server.app:app --host 0.0.0.0 --port 7860
```

### Docker

```bash
docker build -t bug-triage-env .
docker run -p 7860:7860 bug-triage-env
curl http://localhost:7860/health
```

### Python client

```python
from client import BugTriageEnv
from models import BugTriageAction

with BugTriageEnv(base_url="http://localhost:7860").sync() as env:
    # Task 0 — severity
    obs = env.reset()
    print(obs.task_name)    # severity_classification
    print(obs.bug_report)

    result = env.step(BugTriageAction(severity="critical"))
    print(result.reward)    # 0.0 – 1.0
    print(result.observation.info)

    # Task 1 — root cause
    obs = env.reset()
    result = env.step(BugTriageAction(
        component="auth",
        cause="Timezone-naive token compared with UTC datetime."
    ))

    # Task 2 — patch
    obs = env.reset()
    result = env.step(BugTriageAction(patch="""
def calculate_discount(price, pct, coupon):
    discounted = price * (1 - pct / 100)
    return max(0.0, discounted - coupon)
"""))
```

### Baseline inference

```bash
export API_BASE_URL="https://api.openai.com/v1"
export MODEL_NAME="gpt-4o-mini"
export HF_TOKEN="hf_..."
python inference.py
# → baseline_scores.json
```

---

## Action Space

```python
class BugTriageAction(Action):
    severity:  Optional[Literal["critical","high","medium","low"]] = None
    component: Optional[str] = None   # e.g. "auth", "cart"
    cause:     Optional[str] = None   # one-sentence explanation
    patch:     Optional[str] = None   # complete fixed Python function
```

Only fill the fields for the active task. All fields default to `None`.

## Observation Space

```python
class BugTriageObservation(Observation):
    task_id:     int            # 0=easy, 1=medium, 2=hard
    task_name:   str
    bug_report:  str
    stack_trace: Optional[str]  # Tasks 1 & 2
    code_snippet:Optional[str]  # Task 2 only
    test_cases:  Optional[str]  # Task 2 only
    step_count:  int
    done:        bool           # inherited from Observation base
    reward:      float          # inherited from Observation base
    info:        str            # grader feedback
```

---

## Reward Function

### Task 0 — Severity classification (deterministic)

| Prediction vs truth | Score |
|---|---|
| Exact match | 1.0 |
| Adjacent level (e.g. high vs critical) | 0.5 |
| Two+ levels off | 0.0 |

### Task 1 — Root cause identification (deterministic)

```
score = component_match (0.5) + cause_keyword_overlap (0.0–0.5)
```

### Task 2 — Patch validation (execution-based)

```
score = tests_passed / total_tests
```

Runs in a restricted `exec()` sandbox — no file I/O, no network, no imports.

---

## Project Structure

```
bug-triage-env/
├── openenv.yaml                      # OpenEnv spec metadata
├── models.py                         # Pydantic Action + Observation
├── client.py                         # Typed WebSocket client
├── inference.py                      # Baseline script (hackathon required)
├── pyproject.toml                    # Package metadata
├── Dockerfile                        # HF Spaces ready (port 7860)
├── README.md                         # This file (with HF frontmatter)
├── DEPLOYMENT.md                     # Step-by-step deploy guide
├── data/
│   ├── __init__.py
│   └── tasks.py                      # Embedded dataset + graders
├── server/
│   ├── __init__.py
│   ├── app.py                        # FastAPI via create_app()
│   ├── bug_triage_environment.py     # Core RL environment
│   └── requirements.txt              # Pinned server deps
└── tests/
    ├── __init__.py
    └── test_environment.py           # 25+ unit tests
```

---

## Environment Design

**Episode structure**: Single-step. One task per episode. The agent receives a bug, submits one action, gets a reward, episode ends.

**Task cycling**: Deterministic. Episodes cycle `easy → medium → hard → easy → ...`. Each task type cycles through its sample pool for variety.

**Concurrency**: `SUPPORTS_CONCURRENT_SESSIONS = True`. Each WebSocket session gets its own `BugTriageEnvironment` instance — no shared state.

**Reward shaping**: Partial credit at every level avoids sparse-reward collapse. Even on the hard patch task, 3/5 tests passed = 0.6 reward — meaningful gradient signal throughout training.

---

## Baseline Scores

| Task | Model | Expected score |
|---|---|---|
| `severity_classification` | gpt-4o-mini | ~0.75 |
| `root_cause_identification` | gpt-4o-mini | ~0.50 |
| `patch_validation` | gpt-4o-mini | ~0.40 |
| **Average** | | **~0.55** |

---

## Setup

- Python 3.11+
- Docker (for containerized deployment)
- `openenv-core >= 0.2.1`

| Variable | Description |
|---|---|
| `API_BASE_URL` | LLM API endpoint (inference only) |
| `MODEL_NAME` | Model identifier (inference only) |
| `HF_TOKEN` | Hugging Face / API key (inference only) |

---

## License

BSD-3-Clause — same as OpenEnv upstream.

## Acknowledgements

Built on [OpenEnv](https://github.com/meta-pytorch/OpenEnv) by Meta & Hugging Face.
Submitted to the OpenEnv Hackathon 2026 by Seelam Srinivasa Reddy.
