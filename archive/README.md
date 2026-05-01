# archive/

Code that's no longer part of the live build but kept on disk for reference.
Git history alone isn't the system of record here — when we pivot, we park
the old implementation here so it stays reachable without spelunking `git log`.

## Contents

### companion-app-integrations-v1/

The companion app's first-pass architecture (Apr 2026). Before the Poke-style
pivot, the phone app owned OAuth, integration registries, voice-to-integration
routing, and on-device STT. That moved to the cloud backend (`server/`) and the
future web dashboard, leaving the phone as a thin chat client.

Contents:
- `src/integrations/` — gcal, gmail, webhook integrations (ConfigScreen, handler, manifest per integration)
- `src/state/integrationStore.ts`, `oauthStore.ts`, `activityStore.ts`
- `src/core/auth/googleOAuth.ts` — OAuth flow
- `src/core/transcription/` — Groq + mock transcribers (STT is now server-side)
- `src/core/audio/` — audio/base64/wav helpers for on-device STT
- `src/core/router/Router.ts` — voice-transcript → integration routing
- `src/core/memory/MemoryWriter.ts` — local memory persistence
- `src/core/transport/WSTransport.ts` — dev-only pebble-over-websocket transport that piped audio through the STT stack
- `src/core/PebbleService.ts` — orchestrator glueing transport → transcription → router (S4 writes a new one that just pipes audio to the server)
- `src/ui/screens/Home.tsx` — old activity-feed home screen
- `src/ui/screens/Settings.tsx` — old settings with transport/transcription provider config
- `src/ui/screens/Integrations.tsx`, `IntegrationDetail.tsx`, `Onboarding.tsx`

When any of these come back, they'll likely live in `dashboard/` (OAuth, integration config) or `server/` (STT, routing, memory), not in the phone app. The phone keeps only BleTransport + MockTransport for S4, and the new PebbleService there will just stream audio frames to `/ws/chat` over the existing socket.
