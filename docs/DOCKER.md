# Running with Docker (single container)

This is an **optional** alternative to running the app directly with Python and Node. With
Docker you build one self-contained image and run the whole app — backend **and** frontend —
as a single container on one port. Handy for running on a home server, or just to avoid
installing Python/Node yourself.

> If you'd rather not use Docker, see the local setup in the [README](../README.md) or
> [DEPLOY.md](DEPLOY.md) — it does the same thing with two terminals.

## What the image does

The [`Dockerfile`](../Dockerfile) is a multi-stage build:

1. **Stage 1** uses Node to compile the React frontend into static files, then is discarded.
2. **Stage 2** installs the Python backend and copies in those built static files, so
   FastAPI serves the whole app itself.

The result: everything runs on **one port (`8000`)**. Unlike the local dev setup (backend
on `:8000`, Vite dev server on `:5173`), you just open `http://localhost:8000`.

## Prerequisites

- **Docker installed and running.** On Windows that means **Docker Desktop**, which uses
  **WSL2** as its engine (Docker Desktop will prompt to set up WSL2 on first install). On
  macOS/Linux, Docker Engine or Docker Desktop. Verify with `docker --version`.
- **A Google OAuth client + a configured `backend/.env`** — this is the same one-time setup
  needed for any run method. See [DEPLOY.md, section A & B1](DEPLOY.md#a-create-a-google-oauth-client-one-time).

## Build and run

From the project root:

```bash
docker build -t gmail-cleanup .

docker run -p 8000:8000 \
  --env-file backend/.env \
  -v "$PWD/data:/data" \
  gmail-cleanup
```

Then open **http://localhost:8000**.

### Notes

- **`FRONTEND_ORIGIN`** — because everything is served from one origin here, set
  `FRONTEND_ORIGIN=http://localhost:8000` in your `.env` (not `:5173`).
- **`-v "$PWD/data:/data"`** — mounts a host folder for persistence, so your encrypted token
  DB, remembered senders, and reports survive container restarts.
- **`--env-file backend/.env`** — passes your configuration (Google client, secrets, engine
  settings) into the container.

## Verify

- `http://localhost:8000/api/health` → `{"status":"ok"}`
- Open the root URL → **Sign in with Google** → consent → you're back in the app.
- If sign-in fails with `redirect_uri_mismatch`, the redirect URI registered in the Google
  console must match `OAUTH_REDIRECT_URI` in `.env` **exactly** (here, the
  `http://localhost:8000/...` form).
