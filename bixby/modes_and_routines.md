# Samsung Galaxy Bixby Setup: Modes & Routines + Webhook (No-Code)

This is the fastest, most reliable way to trigger OpenClaw from a Samsung Galaxy phone for your live demo.

## 1. Expose your OpenClaw webhook
Run `server.py` on your GCP Compute Engine VM (HTTPS via Caddy/Nginx) or locally with a tunnel (e.g., `cloudflared tunnel --url http://localhost:8080`).

Example endpoint:
```text
https://<your-domain-or-tunnel>/webhook/bixby
```

## 2. Create a Samsung Routine (or Quick Command)
1. Open **Settings → Modes and Routines → Routines → +**.
2. **If:** Choose **Voice command** (or **Bixby Quick Command** / side-button trigger) such as:
   - *"Architect a system"* (create new spec)
   - *"Update my architecture"* (sets `"update_latest": true`)
3. **Then:** Send an HTTP POST using **HTTP Shortcuts** (free Android app supported by Modes & Routines actions) or **Tasker** to:
   - **URL:** `https://<your-domain-or-tunnel>/webhook/bixby`
   - **Method:** `POST`
   - **Headers:**
     - `Content-Type: application/json`
     - `Authorization: Bearer <your-WEBHOOK_SECRET>`
   - **Body (Create v1):**
     ```json
     {
       "prompt": "Design a webhook-driven payment service using AWS SQS and Postgres"
     }
     ```
   - **Body (Update v2 in place):**
     ```json
     {
       "prompt": "Add Redis caching and re-audit",
       "update_latest": true
     }
     ```
4. Read the returned `spoken_response` field aloud (or display it as a notification) on your Galaxy device so judges immediately hear/see the closed-loop result!
