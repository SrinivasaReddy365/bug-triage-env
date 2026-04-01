# Deployment Guide

Step-by-step instructions to push to GitHub and deploy to Hugging Face Spaces.

---

## Step 1: Push to GitHub

```bash
cd bug-triage-env-final

git init
git add .
git commit -m "feat: Bug Triage OpenEnv — initial submission"
git branch -M main

# Create repo on github.com first, then:
git remote add origin https://github.com/YOUR_USERNAME/bug-triage-env.git
git push -u origin main
```

---

## Step 2: Deploy to Hugging Face Spaces

### Option A — HF CLI (recommended)

```bash
pip install huggingface_hub

# Login with your HF token
huggingface-cli login

# Create the Space (Docker SDK, public)
huggingface-cli repo create bug-triage-env --type space --space_sdk docker

# Add HF remote and push
git remote add hf https://huggingface.co/spaces/YOUR_HF_USERNAME/bug-triage-env
git push hf main
```

### Option B — Python API

```python
from huggingface_hub import HfApi

api = HfApi()
api.create_repo(
    repo_id="YOUR_HF_USERNAME/bug-triage-env",
    repo_type="space",
    space_sdk="docker",
    private=False,
)
api.upload_folder(
    folder_path=".",
    repo_id="YOUR_HF_USERNAME/bug-triage-env",
    repo_type="space",
    ignore_patterns=["*.pyc", "__pycache__", ".git", "*.egg-info"],
)
```

### Option C — Web UI

1. Go to https://huggingface.co/new-space
2. Name: `bug-triage-env`, SDK: **Docker**, Visibility: **Public**
3. Upload all files from this folder via the Files tab
4. The README.md already has the required YAML frontmatter at the top

---

## Step 3: Verify the deployment

Your Space URL will be:
`https://YOUR_HF_USERNAME-bug-triage-env.hf.space`

```bash
# Health check (must return 200)
curl https://YOUR_HF_USERNAME-bug-triage-env.hf.space/health

# Reset
curl -X POST https://YOUR_HF_USERNAME-bug-triage-env.hf.space/reset \
  -H "Content-Type: application/json"

# Step (Task 0 — severity)
curl -X POST https://YOUR_HF_USERNAME-bug-triage-env.hf.space/step \
  -H "Content-Type: application/json" \
  -d '{"severity": "critical"}'
```

---

## Step 4: Run local tests

```bash
pip install openenv-core fastapi uvicorn pydantic openai pytest
pytest tests/ -v
```

---

## Step 5: Run baseline inference

```bash
export API_BASE_URL="https://api.openai.com/v1"
export MODEL_NAME="gpt-4o-mini"
export HF_TOKEN="hf_YOUR_TOKEN_HERE"

python inference.py
# Scores saved to baseline_scores.json
# Commit baseline_scores.json before submitting
```

---

## Step 6: Run pre-submission validation

```bash
# Download the hackathon validation script, then:
bash validate-submission.sh \
  https://YOUR_HF_USERNAME-bug-triage-env.hf.space \
  .
```

---

## Submission checklist

- [ ] HF Space URL returns 200 on `/health`
- [ ] `POST /reset` returns valid JSON observation
- [ ] `POST /step` returns reward in [0.0, 1.0]
- [ ] `docker build . && docker run -p 7860:7860` works locally
- [ ] `pytest tests/ -v` — all tests pass
- [ ] `python inference.py` completes in under 20 minutes
- [ ] `baseline_scores.json` committed to repo
- [ ] README.md has HF frontmatter, action/obs docs, task descriptions

---

## Troubleshooting

**Space build fails**: Check that `server/requirements.txt` lists all packages. Run `docker build .` locally to catch issues before pushing.

**`/health` returns 404**: The `create_app()` call registers this endpoint automatically. Make sure `server/app.py` imports and calls `create_app` correctly.

**`openenv validate` fails**: Ensure `openenv.yaml` is in the root (not inside `server/`).

**inference.py fails with auth error**: Set `HF_TOKEN` to a valid API key. If using OpenAI, set `API_BASE_URL=https://api.openai.com/v1`.

**Port mismatch**: HF Spaces always exposes port 7860. The Dockerfile `CMD` and `EXPOSE` are already set to 7860.
