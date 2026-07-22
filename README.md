# api_crud_dashboard

A **Django REST Framework API** backed by PostgreSQL — this app is the
source of truth for its own data, no external mock API involved — paired
with a **React (Vite + TypeScript) single-page frontend**, JWT auth, and an
AI agent that can read and write your data in plain language.

App name used everywhere on the backend: **`apitester`**.

This is a from-scratch rebuild of an earlier version of this project that
mirrored [JSONPlaceholder](https://jsonplaceholder.typicode.com)'s fake API
into a local cache and served a server-rendered Django UI. That's gone —
JSONPlaceholder, the `RemoteUser`/`CustomUser` split, "promotion",
`json_id`, and the template-based dashboard no longer exist anywhere in
this codebase. If you find docs or comments referencing any of that, they're
stale.

---

## 1. Setup

### Backend (Django + DRF)

```bash
python -m venv venv

# macOS / Linux
source venv/bin/activate
# Windows PowerShell
.\venv\Scripts\Activate.ps1

pip install -r requirements.txt

cp .env.example .env   # then edit .env — see below

# Create the Postgres database first (example, using psql):
#   CREATE DATABASE api_dashboard;

python manage.py migrate
python manage.py createsuperuser   # only needed for /admin/ — the API itself uses open registration
python manage.py runserver
```

`.env` keys that matter:

- `DATABASE_URL` — required, no SQLite fallback.
- `SECRET_KEY` — must be a real random string (at least ~32 bytes); it's
  used as the JWT signing key too, and a short/weak value trips Django's
  `InsecureKeyLengthWarning`.
- `OPENAI_API_KEY` — required for `/api/agents/`; without it, agent
  requests return a clean config-error response instead of the page
  failing to load.
- `FRONTEND_URL` — used to build the link inside password-reset emails
  (points at the React app's `/reset-password/:uid/:token` route, not a
  Django page).
- `CORS_ALLOWED_ORIGINS` — must include wherever the frontend is served
  from (`http://localhost:5173` for the Vite dev server).
- `EMAIL_HOST` / `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` / `EMAIL_PORT` /
  `EMAIL_USE_TLS` — Mailtrap sandbox SMTP credentials (see §5). Unlike some
  Django starter setups, there's **no console-backend fallback** here —
  `EMAIL_BACKEND` defaults straight to the SMTP backend, so these need to
  be filled in with working Mailtrap credentials for password reset emails
  to actually send. **Note:** `django-environ`'s `.env` parser is strict
  about `KEY=VALUE` with no spaces around `=` — `EMAIL_HOST = foo` silently
  fails to load (logged as `Invalid line: ...` on server startup) and
  falls back to an empty default, which breaks Mailtrap auth without an
  obvious error at the API layer. If email suddenly stops working, check
  the `runserver` startup log for `Invalid line` warnings first.

### Frontend (React + Vite)

```bash
cd frontend
npm install
cp .env.example .env   # if present; otherwise create .env with:
#   VITE_API_BASE_URL=http://localhost:8000/api
npm run dev
```

Both dev servers need to be running at the same time — Django on
`:8000` (API only, nothing to view at `/`), Vite on `:5173` (the actual
app). Visit `http://localhost:5173`.

### Tests

```bash
python manage.py test apitester
```

93 tests as of this rebuild, across `test_login_security.py`, `test_auth.py`,
`test_viewsets.py`, `test_models.py`, and `test_agents.py`. OpenAI calls are
mocked (no network needed for the agent tests); everything else runs
against a real ephemeral Postgres test database via Django's test runner.

---

## 2. Architecture: two processes, one API contract

- **Backend** (`apitester/`, Django + DRF): a pure JSON API under `/api/`.
  There is no server-rendered UI anymore — Django admin (`/admin/`,
  session-auth) is the one exception, kept as a free data-inspection tool.
- **Frontend** (`frontend/`): a separate Vite-built React SPA that talks to
  the backend exclusively over `fetch`, authenticated with JWTs.
- **Auth flow**: `POST /api/auth/login/` returns an access/refresh token
  pair. The frontend stores both in `localStorage`
  (`frontend/src/api/client.ts`) and attaches
  `Authorization: Bearer <access>` to every request. On a `401`, it
  transparently calls `POST /api/auth/refresh/`, retries the original
  request once with the new access token, and only redirects to `/login`
  if the refresh itself fails. `ROTATE_REFRESH_TOKENS` is on, but
  `token_blacklist` is **not** installed — logout is client-side
  token-discard only, a deliberate gap (server-side revocation would need
  that app added) rather than an oversight.

---

## 3. Data model

One real `User` model (`apitester/models.py`, `AUTH_USER_MODEL`), merging
what used to be a login account and a cached profile into a single row —
`AbstractBaseUser` + `PermissionsMixin`, `email` as `USERNAME_FIELD`, plus
profile fields (`name`, `username`, `phone`, `website`, `address`,
`company`). There's no cached/uncached distinction anymore; every user row
*is* a real account.

`Post`, `Comment`, `Album`, `Photo`, `Todo` are plain models with real
`ForeignKey`s and referential integrity — no more synthetic `json_id`
identifiers, the database's own `id` is the identifier. Ownership:
`Post`/`Album`/`Todo` belong to a `user`; `Comment` belongs to a `post` and
has its own `author` (a real FK, not free-text name/email — a comment's
displayed identity can never diverge from who actually posted it);
`Photo` belongs to an `album` (so its owner is transitive:
`photo.album.user`).

`LoginAttempt` stays a standalone model with `email` as a plain unique
`CharField`, deliberately **not** a FK to `User` — it has to track lockouts
against emails with no matching account (typos, enumeration probes), which
a FK would break on the most common case it exists to catch.

---

## 4. Permissions: read everything, write your own

Any authenticated user can read every `Post`/`Comment`/`Album`/`Photo`/
`Todo` row. Writes require ownership (or staff) via a single
`IsOwnerOrReadOnly` permission class that reads a dotted `owner_field` off
each viewset (`"user"`, `"author"`, or `"album__user"` for the transitive
Photo case).

Two intentional asymmetries:

- **`Comment.post` is unrestricted** — you can comment on anyone's post,
  you just own the comment itself.
- **`Photo.album` is restricted at the serializer level**, not by a
  permission check after the fact — the `album` field's queryset is
  narrowed to the requester's own albums in `PhotoSerializer.__init__`
  (unless staff), so posting into someone else's album is a plain 400
  "invalid choice," never a 403.

`UserViewSet` is **read-only** and only exposes `id`/`name`/`username` to
other users — "read everything" doesn't mean broadcasting email, phone,
address, or company. Full self-profile lives at `GET`/`PATCH
/api/auth/me/`, scoped to the requester; `email` and `password` aren't
editable there (or anywhere else in the API) — that's account-settings
territory that's explicitly out of scope for now.

---

## 5. Login lockout and password reset (Mailtrap)

**Lockout**, unchanged in spirit from the original design: the 6th failed
login attempt for a given email locks it out for 60 seconds
(`LOCKOUT_THRESHOLD = 6`, `LOCKOUT_SECONDS = 60` in
`apitester/auth_views.py`). This now lives inside
`LockoutAwareTokenObtainPairSerializer.validate()` — the same logic as
before, ported from a Django form's `clean()` onto simplejwt's validation
hook, raising a 401 `AuthenticationFailed` instead of an HTML form error.
Still tracked by email in `LoginAttempt`, not by IP or session.

**Forgot password**: `POST /api/auth/password-reset/` with an email always
returns 200 regardless of whether the account exists (no account
enumeration). `PasswordResetRequestView` reuses Django's own
`PasswordResetForm` / `default_token_generator` directly and injects
`{{ frontend_url }}/reset-password/{{ uid }}/{{ token }}/` into the email
via `extra_email_context`, so the emailed link opens the **React app's**
reset page, not a Django-rendered one. `POST
/api/auth/password-reset/confirm/` takes `uid`, `token`,
`new_password1`, `new_password2`.

There's no console-backend fallback anymore — Mailtrap sandbox SMTP is the
default (`EMAIL_BACKEND` defaults to the SMTP backend). Get free sandbox
credentials from [mailtrap.io](https://mailtrap.io) and put them in `.env`
(see §1's `.env` notes, including the "no spaces around `=`" gotcha).
Password reset emails are captured in `django.core.mail.outbox` during
tests, so the suite never hits Mailtrap for real.

---

## 6. The AI agent (`POST /api/agents/`)

`run_agents(prompt, user)` in `apitester/services/agents.py` calls OpenAI's
Chat Completions API (`MODEL = "gpt-5.1"`, `max_completion_tokens` — the
`gpt-5.x` family rejects the older `max_tokens` name). It operates purely
on this app's own Postgres data via the Django ORM — there's no external
API for the agent to call for *data*; the only outbound network call it
makes is to OpenAI itself, to generate the reply.

**Soro and Flux are post-hoc labels**, not separate personas or a routing
decision made in advance — `run_agents` picks the label based on what
actually happened during the turn:

- No tool called, or only read tools (`list_items`/`aggregate_items`)
  → **Soro**.
- A real write happened anywhere in the turn (`create_item`, or a
  confirmed `update_item`/`delete_item`) → **Flux**.

This is tracked across the *whole* turn, not just the first tool call — a
request that needs a lookup before it can write (e.g. "create a photo in
my Vacation Photos album" resolving the album by name via `list_items`
before calling `create_item`) still correctly labels Flux, a bug that
existed briefly during this rebuild and was fixed with a regression test
(`test_lookup_then_write_in_same_turn_labeled_flux`).

### Six resource types, one tool set

`user`, `post`, `comment`, `album`, `photo`, `todo` — all backed by real
ORM queries:

- `list_items(resource_type, json_id?, filters?, limit?)` — default 20,
  capped at 50, real field-name filters (e.g. `{"user": 3}`).
- `aggregate_items(resource_type, group_by, top?)` — real DB aggregation
  (`Count` + `annotate`), not the model counting from a partial list.
- `create_item(resource_type, data)` — persists immediately, no separate
  "save" step, for all six types **including `user`** now:
  - For post/comment/album/photo/todo, the owner is injected server-side —
    the model can never set it via `data`.
  - For `user`, both `email` and `password` must appear **verbatim in the
    requester's own prompt text** — checked in code, not just instructed
    in the system prompt — so the model can never invent, guess, or reuse
    a credential on someone's behalf. Also validates password strength
    (Django's real validators) and email uniqueness before creating.
- `request_item_destructive_action(resource_type, action, json_id)` — the
  gate that unlocks `update_item`/`delete_item` for a follow-up call;
  they're structurally absent from every request until this fires. For
  deletes, the numeric id (or, for `user`/`comment` only, the target's
  email) must appear literally in the user's own prompt before the gate
  proceeds — the model is never trusted to resolve "delete that one" to an
  id on its own.

`user` gets extra restrictions beyond the other five: **no staff bypass**
(self-or-nobody, even for staff — `_write_permission_error` special-cases
this), and `email`/`password`/`staff status` can never be changed on an
*existing* account through chat, no matter how the request is worded —
those three fields are only ever set once, at creation.

The agent is also instructed to stay strictly on-task — small talk or
personal questions ("how are you", "how was your day") get a brief,
professional decline-and-redirect rather than an in-character reply.

`_run_tool` loops (capped at `MAX_TOOL_ITERATIONS = 5`) rather than
assuming one tool call is the end of the story, since a tool result can
itself prompt another tool call (a lookup before a write, or
`aggregate_items` triggering a follow-up `list_items` for a title).

---

## 7. React frontend

Vite + React + TypeScript, hand-written CSS (no UI framework) with its own
design-token system in `frontend/src/index.css` — light/dark via
`prefers-color-scheme`, a violet/indigo accent, General Sans (headings) +
Inter (body) + JetBrains Mono (IDs/data), all loaded via CDN `<link>` tags
in `index.html`.

- **Auth pages**: `LoginPage`, `RegisterPage`, `ForgotPasswordPage`,
  `ResetPasswordPage` (route `/reset-password/:uid/:token`, matching the
  emailed link).
- **`/resources`** — one generic resource browser (`ResourceBrowserPage`)
  covering all six types via a pill-shaped "command-bar" type switcher
  (`components/Switcher.tsx`) instead of six separate CRUD pages. Field
  config per type lives in `api/resources.ts`; ownership (including
  Photo's transitive album-based ownership) is computed client-side to
  match the backend's `IsOwnerOrReadOnly` rules exactly, so edit/delete
  controls only render on records you actually own.
- **`/agent`** — `AgentChatPage`, a transcript UI against `/api/agents/`,
  tagging each reply with the returned `agent` name.
- **`/profile`** — edits `name`/`username`/`phone`/`website` via
  `PATCH /api/auth/me/`.
- **Shared UX**: a hand-rolled toast system (`ToastContext`), a
  promise-based confirm dialog (`ConfirmDialog`, styled — not the browser's
  native `confirm()`) in front of every delete, and loading
  spinners/skeleton rows throughout. `AppShell` provides the sidebar +
  topbar frame, collapsing to an off-canvas drawer under ~900px.

---

## 8. Project layout

```text
api_crud_dashboard(v.1)/
├── manage.py
├── requirements.txt
├── .env.example
├── api_crud_dashboard/        # Django project package (settings, urls)
├── apitester/                 # The one Django app — API only
│   ├── models.py               # User (merged auth+profile), LoginAttempt,
│   │                           #   Post, Comment, Album, Photo, Todo
│   ├── serializers.py
│   ├── permissions.py          # IsOwnerOrReadOnly
│   ├── views.py                 # DRF ViewSets + AgentsView
│   ├── auth_views.py            # RegisterView, LockoutAwareTokenObtainPairView,
│   │                           #   MeView, PasswordReset{Request,Confirm}View
│   ├── urls.py                  # DefaultRouter + auth/agents paths, mounted at /api/
│   ├── admin.py
│   ├── services/
│   │   └── agents.py            # run_agents — single agent, Soro/Flux are
│   │                           #   post-hoc labels based on what actually happened
│   ├── tests/
│   │   ├── test_login_security.py
│   │   ├── test_auth.py
│   │   ├── test_viewsets.py     # ownership enforcement across all 5 writable resources
│   │   ├── test_models.py       # FK cascade sanity
│   │   └── test_agents.py       # every tool, both destructive-gate paths,
│   │                           #   the Soro/Flux labeling invariant, user creation
│   ├── migrations/
│   └── templates/apitester/     # password_reset_email.html, password_reset_subject.txt
│                               #   (the only templates left — render the reset email, not a page)
└── frontend/                   # React + Vite + TypeScript SPA
    ├── index.html                # font <link> tags (General Sans / Inter / JetBrains Mono)
    ├── package.json
    ├── .env                      # VITE_API_BASE_URL
    └── src/
        ├── main.tsx, App.tsx, routes.tsx, index.css   # design-token system lives here
        ├── api/                  # client.ts (JWT + refresh), auth.ts, resources.ts,
        │                       #   agent.ts, errors.ts
        ├── auth/                 # AuthContext.tsx, ProtectedRoute.tsx
        ├── layout/                # AppShell.tsx (sidebar + topbar)
        ├── components/            # Switcher.tsx, ToastContext.tsx, ConfirmDialog.tsx,
        │                       #   Spinner.tsx
        └── pages/                 # LoginPage, RegisterPage, ForgotPasswordPage,
                                  #   ResetPasswordPage, ResourceBrowserPage,
                                  #   AgentChatPage, ProfilePage, NotFoundPage
```
