# Running Gmail Cleanup yourself

This app is **self-hosted** — you run it on your own machine and connect it to your own
Google account. There's no central server and no vendor lock-in: it's a FastAPI backend +
React frontend that you can run with Python/Node directly, or as a single Docker container
on any host (your laptop, a home server, a small VM — anywhere Docker runs).

There are two one-time setup parts:

1. **[A] Create a Google OAuth client** so the app can ask for Gmail access.
2. **[B] Run the app** — locally for dev, or via Docker.

If you want a few other people to use your instance, see **[C] Letting others in**.

---

## A. Create a Google OAuth client (one time)

The app signs users in with Google and uses the Gmail API on their behalf, so you need an
OAuth client in a Google Cloud project. Everything here is on Google's free tier.

1. Go to the [Google Cloud Console](https://console.cloud.google.com/) → create a project
   (or pick an existing one).
2. **APIs & Services → Library** → enable the **Gmail API**.
3. **APIs & Services → OAuth consent screen**:
   - User type **External**, fill in the app name and your email.
   - Add the scope `https://mail.google.com/` (full Gmail access — required to move mail to
     Trash).
   - Leave **Publishing status = Testing** (see section C for why).
4. **APIs & Services → Credentials → + Create credentials → OAuth client ID**:
   - Application type **Web application**.
   - **Authorized redirect URI**: `http://localhost:8000/api/auth/callback`
   - **Authorized JavaScript origin**: `http://localhost:8000` (and `http://localhost:5173`
     if you'll use the Vite dev server).
   - Create it, then copy the **Client ID** and **Client secret**.

> If you later run the app on a different host/port (e.g. a home server at
> `http://192.168.1.10:8000` or behind a domain), add that origin and its
> `…/api/auth/callback` redirect URI here too — they must match `OAUTH_REDIRECT_URI`
> exactly (scheme, host, port, path).

---

## B. Configure and run

### B1. Configure `.env`

Copy [`.env.example`](../.env.example) to `backend/.env` and fill it in:

```ini
GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<your-client-secret>
OAUTH_REDIRECT_URI=http://localhost:8000/api/auth/callback
FRONTEND_ORIGIN=http://localhost:5173        # or http://localhost:8000 for the Docker build

# Generate both of these — never reuse the examples:
SESSION_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(48))">
TOKEN_ENCRYPTION_KEY=<python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">

DATA_DIR=./data
DELETE_OLDER_THAN_DAYS=30
VERIFY_LIST_UNSUBSCRIBE=true
```

`SESSION_SECRET` signs the session cookie; `TOKEN_ENCRYPTION_KEY` encrypts stored OAuth
tokens at rest. Generate fresh values — don't commit them.

### B2. Option 1 — run locally (two processes)

Good for development; the frontend dev server proxies `/api` to the backend.

```bash
# Terminal 1 — backend
cd backend
python -m venv .venv && . .venv/bin/activate    # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Open **http://localhost:5173** and sign in.

### B3. Option 2 — run with Docker (one container)

Prefer one self-contained container on a single port? See **[DOCKER.md](DOCKER.md)** for the
build/run steps and prerequisites. (When serving everything from one origin that way, set
`FRONTEND_ORIGIN=http://localhost:8000` in `.env`.)

### B4. Verify

- `http://localhost:8000/api/health` → `{"status":"ok"}`
- Open the root URL → **Sign in with Google** → consent → you're back in the app.
- If sign-in fails with `redirect_uri_mismatch`, the redirect URI in the Google console
  (section A) must match `OAUTH_REDIRECT_URI` in `.env` **exactly**.

---

## C. Letting other people use your instance

While the OAuth consent screen is in **Testing** mode, only Google accounts you add as
**Test users** can sign in (up to 100):

1. Google Cloud Console → **APIs & Services → OAuth consent screen → Test users → + Add
   users** → add each person's Gmail address.
2. Share your instance's URL with them. On first sign-in they'll see *"Google hasn't
   verified this app"* → **Advanced → Continue** — expected in Testing mode, since this is
   your own unverified client.

Going beyond ~100 users or removing that warning requires **publishing** the app and passing
Google's restricted-scope security assessment (a third-party audit with recurring cost) —
only needed for a broad public launch, not for personal or small-group use.

---

## Operational notes

- **Single instance.** Background scan/cleanup jobs are held in memory, so run **one**
  instance. Scaling out would need a shared job queue (not implemented).
- **Persistence.** Everything stateful lives under `DATA_DIR` (encrypted token DB,
  remembered senders, per-user state, reports). Back up or mount that directory to keep data
  across restarts.
- **Secrets.** `GOOGLE_CLIENT_SECRET`, `SESSION_SECRET`, and `TOKEN_ENCRYPTION_KEY` live only
  in your `.env` (or your host's environment) — never in the repo. Rotate the Google client
  secret if it's ever exposed.
