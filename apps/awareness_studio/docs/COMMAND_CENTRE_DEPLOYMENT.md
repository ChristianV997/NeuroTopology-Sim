# NeuroTopology Command Centre — Deployment Guide

Read-only web UI and FastAPI operations layer for `NeuroTopology-Sim` (`Awareness Studio`), aligned with the Stitch `NeuroTopology Research Command Center` design system (`DESIGN.md`).

> **Scope & Safety:** Read-only by design. Dataset execution and downloads are blocked from the UI. Synthetic sandbox outputs are watermarked (`is_synthetic: true`, `evidence_class: "synthetic_scaffolding"`, `scientific_pass: false`). Not clinical, diagnostic, or ontological evidence.

---

## 1. Local Development

```bash
cd apps/awareness_studio
python -m pip install -e ".[web,embeddings]"
PYTHONPATH=../.. uvicorn awareness_studio.web.app:app --host 127.0.0.1 --port 8000 --reload
```

Open:
- `http://127.0.0.1:8000/command-center` — SCIENCER-D Command Centre v2 (4 workspaces)
- `http://127.0.0.1:8000/` — Research Operations Hub (repository report inventory)
- `http://127.0.0.1:8000/docs` — OpenAPI interactive reference

---

## 2. Production Container (`Dockerfile.web`)

Build from the repository root (`apps/awareness_studio/Dockerfile` remains dedicated to the offline CI test suite):

```bash
docker build -f apps/awareness_studio/Dockerfile.web -t nts-command-centre:latest .
docker run --rm -p 8000:8000 \
  -e PORT=8000 \
  -e AUTH_ENABLED=true \
  -e AUTH_API_KEY="<replace-with-secret>" \
  -e CORS_ALLOW_ORIGINS="https://your-origin.example" \
  nts-command-centre:latest
```

To expose local empirical artifacts read-only, mount your generated `outputs/` directory:

```bash
docker run --rm -p 8000:8000 \
  -v "$(pwd)/outputs:/repo/outputs:ro" \
  nts-command-centre:latest
```

---

## 3. Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | Listening port for `uvicorn` |
| `NEUROTOPOLOGY_REPOSITORY_ROOT` | auto-detected | Root checkout path for `tools/command_center/real_results_adapter.py` |
| `CORS_ALLOW_ORIGINS` | unset | Comma-separated allowed origins (leave empty when same-origin) |
| `AUTH_ENABLED` | `false` | Require `X-Awareness-Key` on write endpoints (`/cmd/orchestrate`, `/airtable/sync/runs`) |
| `AUTH_API_KEY` | unset | Secret key checked when `AUTH_ENABLED=true` |
| `INDEX_BACKEND` | `bm25` | RAG retrieval backend (`bm25` or `embedding`) |
| `EMBEDDING_PROVIDER` | `local_stub` | Embedding backend (`local_stub` for offline use) |
| `TOOLS_ENABLED` | `false` | External lookup tool gating for `/chat` |

---

## 4. Built-in Performance & Security Headers

- `GZipMiddleware` enabled for responses `>= 1024` bytes.
- Static CSS/JS served with `Cache-Control: public, max-age=300`.
- HTML shells (`/`, `/command-center`, visualizer pages) served with `Cache-Control: no-cache`.
- `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin` applied on all responses.
- Zero runtime Tailwind CDN dependency; design tokens and styles load from local `/static/design_tokens.css` and `/static/command_center.css`.
- Single-round-trip bootstrap endpoint `GET /command-center/overview` minimizes startup latency.
- Liveness and readiness probes: `GET /health` (process liveness) and `GET /ready` (verifies required static UI assets are present; returns `503` if missing).
- Interactive shell features: Command Palette (`Ctrl+K` / `Cmd+K` or `Jump`), full workspace hash routing (`#overview`, `#atlas/<id>`, `#workbench`, `#agents`, `#graph`), live iframe `nts:theme` sync, and offline dry-run Airtable sync (`POST /airtable/sync/runs?allow_write=false`).

---

## 5. Reverse Proxy Notes

- Place behind TLS termination (Nginx, Caddy, Cloud Run, Fly.io, etc.) and keep `--proxy-headers` enabled.
- Disable response buffering for SSE endpoints (`POST /chat` with `stream=true` and `GET /cmd/orchestrate/stream`); the app sets `X-Accel-Buffering: no`.
- Keep `--workers 1` when relying on the in-process `_orch_lock` for single-flight dry-run orchestration.
