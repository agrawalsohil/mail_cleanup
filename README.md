# Gmail Cleanup — Web App

A self-hosted, multi-user web app you run on your own machine (`localhost`) — sign in with
Google, scan your full Gmail inbox, download a per-sender count report (Excel), submit a
list of senders to delete (upload `.xlsx`/`.txt` or paste), run the cleanup (move matching
mail to **Trash**), and download an exit cleanup report.

It runs entirely on your own computer: your Gmail tokens and data never leave your machine.

![Gmail Cleanup demo](docs/images/demo.gif)

> Full step-by-step screenshots: [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md).

- **Backend:** FastAPI (`backend/`) — a CLI-free cleanup engine in
  [backend/app/engine/](backend/app/engine/).
- **Frontend:** React + TypeScript + Vite (`frontend/`).
- **Auth:** Google OAuth (signing in with Google grants Gmail access to that mailbox).
- **Run it:** locally with Python + Node, or as a single self-contained **Docker** container
  on any host. See [docs/DEPLOY.md](docs/DEPLOY.md) for the full setup.

## Status

Built and tested end-to-end locally: the full backend API + React journey work, with
**90 passing backend tests** (`pytest`, ruff clean) and a clean frontend `npm run build`.

End-to-end flow (all wired): **sign in with Google → confirm mailbox → scan inbox →
download sender Excel → submit delete-list (paste/.txt/.xlsx) → dry-run preview → apply
(move to Trash) → download exit report (Excel/PDF) + cumulative ledger.**

📸 **See it in action:** [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) — a screenshot-by-screenshot
walk through the full cleanup journey.

Key modules: `app/api/` (routers), `app/engine/` (cleanup engine + scan),
`app/auth/` (OAuth + token store + guards), `app/jobs/` (background scan/cleanup),
`app/intake/` (delete-list parsers), `app/reports/` (Excel), `frontend/src/components/`
(wizard steps).

## Configuration (One-time setup)

Copy [.env.example](.env.example) to `.env` and fill in the Google OAuth client and
secrets. Settings load via `app/settings.py`; `Settings.to_engine_config()` adapts them
into the engine's `Config` so the engine never reads the environment directly.

You'll need a Google OAuth client and Gmail API access first — see
[docs/DEPLOY.md](docs/DEPLOY.md) for the step-by-step Google Cloud setup and how to add
yourself (and others) as test users.

## Backend — run & test

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Run the API (http://localhost:8000 ; docs at /docs)
uvicorn app.main:app --reload --port 8000

# Tests (pure, no network)
pytest
```

## Frontend — run

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173 ; proxies /api -> :8000
npm run build      # type-check + production build
```

## Run with Docker (optional)

Prefer a single self-contained container instead of running Python + Node directly? See
**[docs/DOCKER.md](docs/DOCKER.md)** — build one image and serve the whole app on
`http://localhost:8000`.



## Safety model

- Cleanup moves mail to **Trash** (recoverable), never permanent-deletes in this flow.
- Only mail **older than** `DELETE_OLDER_THAN_DAYS` is ever touched.
- A dry-run preview is required before any apply.
- Every Gmail-touching request re-verifies the live profile email matches the session.

## Privacy

**This app runs entirely on your own machine.** There is no hosted service, no shared
server, and no third party involved.

- Your Gmail data and OAuth tokens **never leave your computer** — they're stored locally
  under `DATA_DIR` (the OAuth token is encrypted at rest) and used only to call the Google
  Gmail API directly from your machine.
- **Nothing is sent to the author or any external service.** The only outbound network
  calls the app makes are to Google's own OAuth and Gmail APIs — there is no analytics,
  tracking, or "phone home". (It keeps a local `usage.jsonl` log under `DATA_DIR` for your
  own reference; that file stays on your machine and is sent nowhere.)
- Your email content is **never read, mined, profiled, or used for any commercial,
  industry, training, or advertising purpose.** The app only counts mail per sender and
  moves the senders you choose to Trash.
- The Google sign-in talks to Google and to your local app only — you grant access to *your
  own* mailbox, and you can revoke it any time from your
  [Google Account permissions](https://myaccount.google.com/permissions).
- It's fully open source, so you can read exactly what it does before running it.

## License

[MIT](LICENSE) — free to use, modify, and distribute. Provided as-is, with no warranty;
you run it against your own Gmail account at your own risk.
