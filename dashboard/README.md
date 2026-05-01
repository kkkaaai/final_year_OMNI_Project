# omni dashboard

Developer-facing web UI for omni-brain. Sign in, mint API tokens for the
inbound API, watch the thread roll in from your phone / pebble / scripts.

## Layout

```
dashboard/
  src/
    app/
      layout.tsx, globals.css     shared shell + palette
      page.tsx                    auth-gated redirect
      login/page.tsx              email + password
      tokens/page.tsx             mint / list / revoke API tokens
      thread/page.tsx             read-only scroll of the conversation
    components/Header.tsx         top nav + sign-out
    lib/api.ts                    fetch wrapper, reads NEXT_PUBLIC_OMNI_SERVER
    lib/auth.ts                   JWT in localStorage, login/signup helpers
```

## Local dev

```bash
cd dashboard
cp .env.local.example .env.local   # points at http://127.0.0.1:8765 by default
npm install
npm run dev                        # http://localhost:3000
```

Run omni-brain separately (`cd server && uvicorn …`). The dashboard is
client-only — no SSR calls hit the server.

## Build / deploy

```bash
npm run build && npm run start     # http://localhost:3000 in prod mode
```

Deploy target is Vercel. Set `NEXT_PUBLIC_OMNI_SERVER=https://omni-brain.fly.dev`
in the project env vars. Static export works too if you'd rather host it
alongside the server.
