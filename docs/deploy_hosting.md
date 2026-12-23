# Permanent HTTPS Hosting (No More Restarting `uvicorn` / `cloudflared`)

Your repo now includes a production `Dockerfile`, `.dockerignore`, and `render.yaml`.
Once deployed, paste the permanent `https://.../webhook/bixby` URL into **HTTP Shortcuts** once and you never need to keep your laptop awake.

---

## Option 1: Google Cloud Run (Recommended — 1 Command)

Gives you a permanent `https://*.run.app` URL with automatic HTTPS, zero VM maintenance, and generous free-tier usage.

```bash
gcloud run deploy bixby-openclaw \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars "DEMO_MODE=false,GEMINI_MODEL=gemini-3.5-flash-lite" \
  --set-env-vars "WEBHOOK_SECRET=YOUR_SECRET,GEMINI_API_KEY=YOUR_GEMINI_KEY,TAVILY_API_KEY=YOUR_TAVILY_KEY,NOTION_API_KEY=YOUR_NOTION_KEY,NOTION_PARENT_PAGE_ID=YOUR_PARENT_PAGE_ID"
```

*(For stronger production hygiene, store API keys in **Google Secret Manager** and mount them with `--set-secrets` instead of plain `--set-env-vars`.)*

Verify it's live:
```bash
curl https://<your-cloud-run-url>/health
```

---

## Option 2: Render (GitHub Auto-Deploy)

1. Push this repo to GitHub (confirm `.env` is **not** committed — it's already in `.gitignore`).
2. In [Render](https://render.com), click **New → Blueprint** and select your repo (`render.yaml` is detected automatically).
3. Fill in the secret env vars when prompted (`WEBHOOK_SECRET`, `GEMINI_API_KEY`, `TAVILY_API_KEY`, `NOTION_API_KEY`, `NOTION_PARENT_PAGE_ID`).
4. Wait ~2 minutes for the build → copy your permanent `https://bixby-openclaw-notion.onrender.com/webhook/bixby` URL into **HTTP Shortcuts**.

*(Note: On Render's free tier, the service sleeps after 15 min idle — the first wake-up request can take ~30–50s. Cloud Run cold-starts in ~2–3s.)*

---

## Important Security Note
- Always use a **strong random `WEBHOOK_SECRET`** because Cloud Run/Render URLs are publicly reachable (your server enforces constant-time Bearer auth + per-IP rate limiting of 20 req/min).
- Never commit `.env` or hardcode tokens in `Dockerfile` or `render.yaml`.
