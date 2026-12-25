# Supabase setup for Sonora

This repository includes the first database and storage-security migration for the cloud library. It is a foundation, not a completed account integration: the current FastAPI/React app still uses local JSON files and local MP3s. Do not expose the current app as a multi-user service until the API has been migrated to enforce the ownership model below.

## 1. Create the Supabase project

1. Create a project at https://supabase.com/dashboard.
2. Choose a strong database password and keep it in a password manager.
3. In **Project Settings → API**, copy the Project URL and the publishable (or anon) key.
4. Never put the service-role key in the browser or commit it to Git.

## 2. Apply the database migration

Open **SQL Editor** in the Supabase dashboard and run the contents of:

`supabase/migrations/202612250001_cloud_library.sql`

It creates:
- `audiobooks` and `chapters` tables linked to Supabase Auth users.
- Row Level Security policies so signed-in users can access only their own records.
- A private `sonora-audio` Storage bucket with per-user object policies.

Audio object paths must begin with the authenticated user's UUID, for example:
`<user-uuid>/<audiobook-uuid>/chapter-001.mp3`.

## 3. Auth and application wiring still required

The next implementation step is to connect Supabase Auth in React and verify access tokens in FastAPI, then replace every local metadata/audio endpoint with owner-scoped database and private-storage operations. This includes generation, progress polling, chapter playback, merged downloads, ZIP downloads, deletion, and signed playback URLs. Do not simply add login while leaving the existing public `/audio/{filename}` or audiobook-ID endpoints available: that would leave customer files exposed.

Required frontend environment values (keep these in `frontend/.env.local`, not Git):

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_ANON_KEY=YOUR_PUBLISHABLE_OR_ANON_KEY
```

The backend will need the same project URL and a server-side verification configuration. A service-role key, if later needed for trusted background workers, must be stored only in the server's secret environment and never returned to the frontend.

## Current status

- [x] Define user-owned audiobook and chapter records.
- [x] Add database row-level security.
- [x] Add private audio bucket and per-user storage policies.
- [ ] Connect signup, login, logout, email verification and session refresh.
- [ ] Enforce JWT authentication and ownership on every API route.
- [ ] Move generated audio to private object storage and issue short-lived signed URLs.
- [ ] Move background generation to durable workers and persist job state.
- [ ] Add account, storage and cross-user isolation tests.

This staged migration intentionally does not claim that accounts or cloud storage are live yet.
