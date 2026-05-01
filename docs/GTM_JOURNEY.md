# OMNI-FT: From Hackathon to Installable Product

**Date**: March 4, 2026
**Branch**: `gtm/cloud-api`
**Status**: MVP complete — sign up, sign in, voice commands working via .dmg

---

## The Mission

Convert a hackathon project (voice-controlled Mac automation powered by fine-tuned Ministral 8B) into a downloadable consumer product. The goal: users download a .dmg, sign in, and start using it — no API keys, no terminal, no Python setup.

Reference model: [Wispr Flow](https://wispr.flow) — download, sign in, use.

---

## Architecture Overview

```
User's Mac                                    Supabase Cloud
┌─────────────────────────────────┐    ┌──────────────────────────────┐
│  OMNIFT 2.0.app (.dmg install)  │    │  Auth (email + Apple)        │
│                                 │    │                              │
│  Swift UI + Menu Bar            │    │  Edge Functions:             │
│    ├─ Sign In / Account         │───>│    /whisper    → OpenAI API  │
│    ├─ Settings                  │    │    /chat-comp  → HF Endpoint │
│    └─ Overlay (progress)        │    │    /account    → user info   │
│                                 │    │                              │
│  Bundled Python Backend         │    │  Database:                   │
│    ├─ Orchestrator (agent loop) │    │    profiles, credits,        │
│    ├─ Executors (5 layers)      │    │    usage_log                 │
│    ├─ Memory (SQLite + FTS5)    │    │                              │
│    └─ Dashboard (web UI)        │    │  Billing:                    │
│                                 │    │    deduct_credits() RPC      │
│  localhost:8000 (internal)      │    │    refund_credits() RPC      │
└─────────────────────────────────┘    └──────────────────────────────┘
```

**Key insight**: The agentic loop MUST run locally because it controls the user's screen across multiple turns. The cloud is only a thin proxy for auth, billing, and forwarding to LLM/Whisper APIs.

---

## What We Built (4 Phases)

### Phase 1: Supabase Cloud API

**Goal**: Set up authentication, billing, and proxy edge functions so users never need API keys.

#### Supabase Project Setup
- Created Supabase project (ref: `ifkxjpylpahfptrdhxos`)
- Configured email/password authentication
- Disabled email confirmation (was causing HTTP 400 on sign-in — the confirmation link redirected to localhost which broke the flow)
- Set up Apple Sign-In provider (requires Apple Developer Program)

#### Database Schema (`supabase/migrations/001_create_usage_tables.sql`)
- **`profiles`** table: extends `auth.users` with `plan` (free/pro), RLS policies
- **`credits`** table: `balance_cents` per user, defaults to 500 ($5.00 free credits on signup)
- **`usage_log`** table: every proxied API call logged with endpoint, tokens, cost
- **`handle_new_user()` trigger**: auto-creates profile + credits on auth.users insert
- **`deduct_credits()` RPC**: atomic check-and-deduct before upstream API calls
- **`refund_credits()` RPC**: refunds on upstream failure (e.g., Whisper API error)

#### Edge Functions
All edge functions live in `supabase/functions/` with shared helpers in `_shared/`.

1. **`whisper/index.ts`** — Whisper transcription proxy
   - Authenticates user JWT via `authenticateRequest()`
   - Estimates cost from audio file size (~1 cent/minute)
   - Deducts credits atomically BEFORE calling OpenAI
   - Forwards multipart form to `api.openai.com/v1/audio/transcriptions`
   - Refunds credits if upstream fails
   - Logs usage to `usage_log`

2. **`chat-completions/index.ts`** — LLM proxy
   - Same auth + billing pattern
   - Forwards to HuggingFace Inference Endpoint (vLLM, OpenAI-compatible)
   - Supports streaming (SSE passthrough) and non-streaming
   - Cost based on token count (prompt + completion)

3. **`account/index.ts`** — User account info
   - Returns profile, credits balance, and recent usage
   - Used by AccountView in the Mac app

#### Shared Helpers (`supabase/functions/_shared/`)
- **`auth.ts`**: Validates user JWT, creates Supabase client with service role key
- **`cors.ts`**: CORS headers for edge functions
- **`env.ts`**: `requireEnv()` helper that throws on missing secrets

#### Edge Function Secrets (set in Supabase Dashboard)
- `OPENAI_API_KEY` — for Whisper transcription
- `MISTRAL_API_KEY` — for content generation fallback
- `SUPABASE_URL` — project URL
- `SUPABASE_ANON_KEY` — anonymous key
- `SUPABASE_SERVICE_ROLE_KEY` — service role key (for auth validation)

#### Critical Fix: JWT Verification
Edge functions were deployed with `--no-verify-jwt` flag because Supabase's gateway JWT verification conflicted with our custom auth. Our edge functions still validate tokens themselves via `authenticateRequest()` which calls `supabase.auth.getUser(token)`.

```bash
npx supabase functions deploy whisper --no-verify-jwt
npx supabase functions deploy chat-completions --no-verify-jwt
```

---

### Phase 2: Backend Changes — Proxy Routing

**Goal**: Make the Python backend route LLM calls through Supabase proxy when a user is authenticated.

#### Config Changes (`backend/config.py`)
- Added `PROXY_ENABLED` flag (default: False for dev, True for consumer)
- Added `PROXY_BASE_URL` setting (Supabase functions URL)
- Added URL validator: only allows `*.supabase.co` domains
- Preserved direct HF/Mistral/Ollama calls for dev mode

#### Orchestrator Changes (`backend/services/orchestra/orchestrator.py`)
- Added `auth_token` parameter to `run_agent_loop()`
- When `proxy_enabled=True` and token present: routes to `{proxy_base_url}/chat-completions`
- Token passed as `Authorization: Bearer <token>` header
- Falls back to direct provider calls if no token (dev mode)

#### Route Changes
- `routes/orchestrate.py`: accepts `auth_token` from request, passes to orchestrator
- `routes/ws_agent.py`: accepts `auth_token` in WebSocket handshake query params

#### Security
- Environment allowlist: backend subprocess inherits only necessary env vars, not parent's full environment
- `proxy_base_url` validator prevents SSRF
- CORS restricted to localhost origins

---

### Phase 3: Mac App — Authentication UI

**Goal**: Add sign-in/sign-up flow, wire auth tokens through the entire pipeline.

#### New Files

1. **`Services/AuthManager.swift`** — Core auth service
   - Email/password sign-in and sign-up via Supabase REST API
   - Sign in with Apple via `ASAuthorizationController`
   - Apple token exchange with Supabase (`/auth/v1/token?grant_type=id_token`)
   - JWT token management: store in Keychain, auto-refresh before expiry
   - Session restore on app launch (refresh token from Keychain)
   - `validToken() async -> String?` — returns fresh token, refreshing if needed

2. **`UI/SignInView.swift`** — Sign-in / sign-up screen
   - Email + password fields
   - Toggle between sign-in and sign-up modes
   - "Sign in with Apple" button
   - Error message display (e.g., "Sign in failed: Invalid login credentials")
   - Clean Apple-style design

3. **`UI/AccountView.swift`** — Account info + sign out
   - Shows user email
   - Shows credit balance (fetched from `/functions/v1/account`)
   - Sign out button (clears Keychain tokens)

#### Modified Files

4. **`Services/WhisperClient.swift`** — Dual-mode transcription
   - `init(supabaseToken:)` — proxy mode: calls `{supabaseURL}/functions/v1/whisper`
   - `init(apiKey:)` — dev mode: calls OpenAI directly
   - Same multipart form upload, same response parsing

5. **`AppDelegate.swift`** — Auth-aware pipeline
   - `resolveWhisperClient()`: if authenticated → proxy mode, else → direct with API key
   - Auth token threaded through: Fn press → record → transcribe → route command
   - Token passed to `BackendClient` for proxied LLM calls

6. **`UI/SettingsView.swift`** — Added auth section
   - Shows SignInView or AccountView based on `authManager.isAuthenticated`
   - Behavior and Permissions sections below

7. **`UI/MenuBarView.swift`** — Fixed settings button
   - Replaced manual `NSApp.sendAction(Selector(("showSettingsWindow:")))` with `SettingsLink`
   - The manual approach didn't work from `MenuBarExtra` context

8. **`OMNIFTApp.swift`** — Added AuthManager to environment
   - `Settings` scene passes `.environmentObject(appDelegate.authManager)`

9. **`Utils/KeychainHelper.swift`** — Already existed, wired up for auth
   - `save(token:forKey:)`, `get(forKey:)`, `delete(forKey:)`
   - Used for: `access-token`, `refresh-token`, `user-email`

10. **`Secrets.swift`** — Supabase config (not in git)
    - `supabaseURL` — project URL
    - `supabaseAnonKey` — anonymous key (safe for client)
    - `mistralAPIKey`, `openAIAPIKey` — dev mode fallback keys

---

### Phase 4: App Bundling — Python in .app

**Goal**: Bundle the Python backend inside the .app so users don't need Python installed.

#### `scripts/bundle_backend.sh`
Vendors a complete Python environment into the .app bundle:
- Creates Python venv with `--copies` (not symlinks)
- Embeds Python.framework into the venv (self-contained)
- Fixes dylib paths with `install_name_tool` → `@executable_path/../Python.framework/Python`
- Re-signs Python binaries with ad-hoc signature
- Installs pip dependencies from `backend/requirements.txt`
- Verifies `sqlite-vec` C extension loads correctly
- Copies backend source, dashboard, and config
- Cleans `.pyc` bytecode files
- Output: `build/Resources/` (~42MB)

#### `scripts/build_dmg.sh`
Full build pipeline:
1. **Bundle backend** — runs `bundle_backend.sh`
2. **Generate Xcode project** — `xcodegen generate`
3. **Build Swift app** — `xcodebuild -configuration Release`
4. **Inject resources** — copies `python-env/`, `backend/`, `dashboard/` into `.app/Contents/Resources/`
5. **Codesign** — self-signed with entitlements (ad-hoc for dev, Developer ID for distribution)
6. **Create DMG** — staging folder with .app + Applications symlink, `hdiutil create`
- Output: `build/OMNIFT-2.0-Installer.dmg` (~23MB)

#### `Services/BackendProcessManager.swift`
Manages the bundled Python backend as a subprocess:
- Locates `python-env/bin/python3` inside `.app/Contents/Resources/`
- Spawns `uvicorn main:app --port 8000` as `Process()`
- Monitors process health, restarts on crash
- Environment allowlist: only passes necessary env vars (no parent inheritance)
- Kills subprocess on app termination
- Falls back to external backend URL for dev mode

#### Entitlements (`OMNIFT.entitlements`)
Added for bundled Python:
- `com.apple.security.cs.allow-unsigned-executable-memory` — required for Python JIT/FFI
- `com.apple.security.cs.disable-library-validation` — required for Python C extensions (sqlite-vec, etc.)

#### Xcode Project (`project.yml`)
- Bundle ID: `com.omnift.app2`
- Product name: `OMNIFT 2.0`
- Deployment target: macOS 15.0
- Swift 6.0, hardened runtime enabled
- Post-build script copies bundled resources from `build/Resources/`

---

## Issues Encountered and Fixed

### 1. Settings Window Not Opening
**Symptom**: Clicking "Settings..." in the menu bar did nothing.
**Cause**: `NSApp.sendAction(Selector(("showSettingsWindow:")))` doesn't work reliably from `MenuBarExtra` context — the popover dismissal interferes with window creation.
**Fix**: Replaced with `SettingsLink` (SwiftUI's native approach for opening Settings from menu bar apps).

### 2. Sign Up Rate Limited (HTTP 429)
**Symptom**: "Sign up failed (HTTP 429)" on first attempt.
**Cause**: Supabase free tier has aggressive rate limits on `/auth/v1/signup` (2-3 requests/minute).
**Fix**: Wait and retry. For testing, create users via Supabase Dashboard instead.

### 3. Email Confirmation Blocking Sign-In (HTTP 400)
**Symptom**: Account created but sign-in returned HTTP 400.
**Cause**: Supabase email confirmation was enabled. The confirmation link redirected to `localhost:3000` (Supabase default site URL) which didn't complete the verification properly.
**Fix**: Disabled "Confirm email" in Supabase Dashboard → Authentication → Sign In / Providers → Email. For production, set a proper Site URL and confirmation redirect.

### 4. Whisper Transcription Failed (HTTP 401)
**Symptom**: "Transcription failed" after successful sign-in.
**Cause**: Supabase's API gateway has its own JWT verification that runs BEFORE the edge function code. It was rejecting the user's JWT with `{"code":401,"message":"Invalid JWT"}`.
**Fix**: Redeployed edge functions with `--no-verify-jwt` flag. Our functions still validate tokens via `authenticateRequest()` → `supabase.auth.getUser(token)`, so security is preserved.

```bash
npx supabase functions deploy whisper --no-verify-jwt
npx supabase functions deploy chat-completions --no-verify-jwt
```

### 5. Missing User Profile/Credits
**Symptom**: Potential 402 errors if user was created before migration.
**Cause**: The `handle_new_user()` trigger only fires for users created AFTER the migration is applied.
**Fix**: Manually insert profile + credits via SQL Editor for pre-existing users. New users get auto-provisioned.

---

## File Inventory (New GTM Files)

```
supabase/
├── config.toml                          # Supabase project config
├── .gitignore
├── migrations/
│   └── 001_create_usage_tables.sql      # profiles, credits, usage_log, RPC functions
└── functions/
    ├── import_map.json                  # Deno import map
    ├── _shared/
    │   ├── auth.ts                      # JWT validation helper
    │   ├── cors.ts                      # CORS headers
    │   └── env.ts                       # Environment variable helper
    ├── whisper/
    │   └── index.ts                     # Whisper transcription proxy
    ├── chat-completions/
    │   └── index.ts                     # LLM proxy (HF Endpoint)
    └── account/
        └── index.ts                     # User account info

mac-app/OMNIFT/
├── Services/
│   ├── AuthManager.swift                # Supabase auth + Apple Sign-In + Keychain
│   └── BackendProcessManager.swift      # Spawn/monitor bundled Python backend
└── UI/
    ├── SignInView.swift                 # Sign-in / sign-up screen
    └── AccountView.swift               # Account info + sign out

scripts/
├── bundle_backend.sh                    # Vendor Python venv for .app embedding
└── build_dmg.sh                         # Build, sign, and package as DMG
```

---

## How to Build

```bash
# 1. Create Secrets.swift (not in git)
cat > mac-app/OMNIFT/Secrets.swift << 'EOF'
enum Secrets {
    static let supabaseURL = "https://YOUR_PROJECT.supabase.co"
    static let supabaseAnonKey = "YOUR_ANON_KEY"
    static let mistralAPIKey: String = ""      // dev mode only
    static let openAIAPIKey: String = ""       // dev mode only
    static let elevenLabsAPIKey: String = ""   // optional TTS
}
EOF

# 2. Deploy Supabase edge functions
npx supabase functions deploy whisper --no-verify-jwt
npx supabase functions deploy chat-completions --no-verify-jwt
npx supabase functions deploy account --no-verify-jwt

# 3. Set edge function secrets (Supabase Dashboard → Edge Functions → Secrets)
# OPENAI_API_KEY, MISTRAL_API_KEY, SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY

# 4. Run the migration (Supabase Dashboard → SQL Editor → paste 001_create_usage_tables.sql)

# 5. Build the DMG
./scripts/build_dmg.sh
# Output: build/OMNIFT-2.0-Installer.dmg (~23MB)
```

---

## What's Next

- [ ] Apple Developer Program enrollment ($99/yr) for code signing + notarization
- [ ] Sign in with Apple configuration (Service ID, key, redirect URL)
- [ ] Custom SMTP for transactional emails (Supabase free tier is rate-limited)
- [ ] Stripe integration for Pro subscriptions
- [ ] Usage dashboard in AccountView (show credit history)
- [ ] Auto-update mechanism (Sparkle framework)
- [ ] Proper Site URL configuration for email flows
- [ ] App Store alternative: direct download with Gatekeeper bypass instructions
- [ ] Rate limiting on edge functions (per-user, not just Supabase's global limits)
- [ ] Error telemetry (Sentry or similar)

---

## Stats

- **Total new files**: 22 (Supabase + Swift + scripts)
- **Lines changed**: ~800+ across 26 modified files
- **DMG size**: ~23MB
- **App size**: ~44MB (includes bundled Python + backend + dashboard)
- **Free credits**: $5.00 per user on signup
- **Time from hackathon to installable product**: 2 days
