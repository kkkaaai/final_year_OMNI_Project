# OMNI — product vision

> **A walkie-talkie for AI agents.** You pick it up, hold a button, speak a
> command. An agent of your choice does the work. A haptic buzz confirms it.
> A companion app holds the history when you want the detail.

_Last updated: 2026-04-20_

---

## The thesis

Hardware for agentic computing isn't a phone replacement, a pendant that
listens all day, or a screenless smart speaker. It's a **tactile, push-to-talk
I/O device** — a pebble — whose only job is to let you talk to agents the way
you talk to teammates on a radio.

The pebble is deliberately dumb. It doesn't ship a model, doesn't pick an
ecosystem, doesn't run a custom OS. It ships an **interaction model** — hold to
talk, release to send, feel the reply — and a **communication layer** that
routes your voice to whichever agent you've tuned to.

## The three-layer model

Every AI hardware attempt fails when it tries to own all three layers at once.
Humane tried. Rabbit tried. We won't.

| Layer | What it is | Who owns it |
|---|---|---|
| **Ears / Mouth** | Pebble — mic, button, haptics, battery, radio | Us |
| **Brain** | The model + agent orchestration | Anthropic (Claude) by default; user choice otherwise |
| **Body** | Executors that actually do things — drive the Mac, write to memory, control the home | Us, ecosystem |

The hardware stays useful for a decade. The brain gets smarter every quarter.
The body is where the durable moat lives — everyone will have a mic; very
few people will have a curated library of things an agent can reliably *do*
on your behalf.

## Why the walkie-talkie frame works

Walkie-talkies are already in people's heads. The frame answers the three
questions every AI device has fumbled:

- **When is it listening?** When I press the button. No privacy theater, no
  "Hey \_\_\_" shame.
- **What's the shape of an interaction?** Short barks. "Send that email.
  Remind me tomorrow. Find Jenny's address." Agents are good at executing
  short orders and mediocre at long conversations.
- **What does it do when I'm not using it?** Nothing. It's a pebble. No
  guilt, no attention-seeking notifications.

It also ships with a native concept — **channels**. Walkie-talkies let you
switch which conversation you're joining. Our pebble will let you switch
which agent picks up the phone. This maps directly to the multi-brain world
users are moving into: one channel for Mac control, one for memory, one for
whatever custom agent you plug in.

## The Anthropic alignment

Anthropic has been explicit: they build models, agent infrastructure (Claude
API, Agent SDK, MCP, an MCP-compatible LLM client), and developer tools. They do not build
consumer hardware. Their ecosystem strategy is for third-party hardware and
software to speak MCP — every MCP-speaking device expands Claude's surface
area without Anthropic carrying the BOM.

Our pebble speaks MCP natively. The default brain is Claude. We are explicitly
complementary, not competitive. The pitch in three sentences:

> Pebble talks to Claude. Claude has all your memories via MCP. Claude drives
> your Mac, inbox, calendar via MCP. You never have to pick up your phone for
> a small task again.

That sentence fits entirely inside Anthropic's ecosystem strategy. Every pebble
sold = more Claude API calls + a living MCP showcase. There is every reason
for Anthropic to want us to succeed.

## Design principles

These are load-bearing. Break them and the product becomes something else.

1. **One button, hold to talk, double-press to cancel.** No multi-button
   combos, no gestures, no soft UI. If it needs a computer-shaped interaction,
   it belongs in the companion app, not on the pebble.
2. **Haptic, not audio, in v1.** No speaker. A short vocabulary of buzz
   patterns tells you what happened. Speakers create acoustic privacy problems
   and force bigger batteries.
3. **Private by default.** The mic is off unless the button is held. No
   always-listening mode. This is also the simplest security story to
   communicate.
4. **Brain-agnostic.** The pebble is I/O. It must work with Claude today, and
   with whatever ships next year. The moment we lock to one model, we become
   Rabbit.
5. **Pebble-sized.** Under 30 g, fits inside a closed fist, a single
   illuminated ring, no screen. If you put a screen on it you've built a
   phone.
6. **Companion app is the detail surface, not the primary UI.** The pebble
   should be useful without ever opening the app.

## Haptic vocabulary (v1)

Five patterns maximum. Adding a sixth means killing one first. Users must be
able to learn the whole vocabulary in 30 seconds.

| Pattern | Meaning | When |
|---|---|---|
| Continuous light buzz | Listening | While button is held |
| Single short pulse | Heard you — working on it | On button release |
| Double pulse | Done ✓ | Task complete |
| Long single pulse | Something went wrong — check the app | On error |
| Triple rapid | Needs your input — check the phone | Agent asks clarification |

Acknowledgement and completion are **different events**. "I heard you" is not
the same as "I sent the email." Conflating them into one buzz is confusing,
so we spend two patterns on it.

_Consider adding:_ sharp triple-distinct for "cancelled" once we ship the
cancel gesture (double-press).

## Companion app scope

Three pages, not ten. Ship the bare minimum; let feedback tell you what's
missing.

1. **Timeline** — every interaction: what you said, how the agent
   interpreted it, what actions it took, what happened. This is the
   **trust surface** — without it, users stop trusting the pebble after one
   wrong action.
2. **Errors / attention** — red-badged list. Failed tasks, destructive
   actions needing approval ("agent wants to send $500 to John — confirm?").
   Clearing is a deliberate user action.
3. **Settings** — pairing, active channels, haptic intensity, privacy.

Explicitly NOT in v1: voice playback, manual chat mode, custom haptic
patterns.

**Native OS notifications on task complete.** The app should push a Mac/iOS
banner when an agent action finishes. Most users will glance at notifications
without opening the app at all — this is a UX win for free.

## Destructive-action policy

When the agent is about to do something consequential (send money, email
boss, delete a file, book travel), the flow is:

1. Agent-level classifier labels action risk.
2. Low-risk → execute immediately, haptic double-pulse when done.
3. High-risk → agent pauses, pebble triple-rapid buzzes, app shows a
   confirmation card. User taps ✓ (or speaks again on the pebble) to proceed.

Default to "confirm" for anything involving money, DMs, deletion, or
irreversible external state. We let Claude's classification do the work; we
don't hardcode rules.

## 5–6 month critical path

Pick one form factor first; don't fan out. I'd pick the desk puck because
it sidesteps all the battery/wireless problems and the Mac executors already
exist.

| Month | Ship |
|---|---|
| 1–2 | **Jarvis Desk Puck v1.** USB-C + BLE. Wake, push-to-talk, transcript to local OMNI backend, executors stream back, TTS reply (or haptic only). Working prototype in your own hands. |
| 2–3 | **Expose OMNI executors as an MCP server.** Now any MCP client can drive the Mac without the hardware. Hardware becomes one of many clients. |
| 3–4 | **Brain SDK.** One YAML + a manifest for third parties to register a channel. Not LangChain-complex. |
| 4–5 | **Battery-powered pendant revision.** v2 PCB with proper power delivery — no more brownouts. |
| 5–6 | **Developer preview.** Open-source firmware + reference MCP server. Apply for Anthropic developer partner program. |

## What NOT to build

Graveyards full of companies that tried these:

- **Your own model.** Even a small one. Humane died here.
- **Cellular / LTE in v1.** Regulatory certs alone eat four months.
- **A phone replacement narrative.** Ten-billion-dollar company move. We're
  building a hundred-million-dollar company — augment, don't replace.
- **Closed ecosystem.** Be the Shopify, not the Rabbit.
- **Local LLM inference on the MCU.** Current ESP/NRF-class chips can't run
  anything useful. Route to the cloud.

## Positioning vs existing AI hardware

| Product | Frame | Why it struggled |
|---|---|---|
| **Humane AI Pin** | Phone replacement | Tried to own all three layers (hw + model + OS). Dead. |
| **Rabbit R1** | Agent layer lock-in | Owned the brain, bet everything on LAM. Mostly dead. |
| **Friend pendant** | Always-on companionship | Ambient, no actions. Novelty. |
| **Limitless / Bee** | Meeting summaries | Passive capture, not agency. Niche. |
| **Poke (Interaction)** | Text-based agent buddy | Software. No hardware, no mic, no action surface. |

**OMNI pebble:** push-to-talk + real actions on existing devices + agent-
agnostic. The only one in the list that combines intent-to-action with
brain neutrality.

## Open questions (next decisions)

- **Naming.** "Walkie-talkie for agents" is internal shorthand; the product
  needs a short tactile name that fits in the sentence "where's my ___?".
  Candidates: Pebble, Badge, Chime, Call, Ping, Bark.
- **First form factor.** Desk puck (safe) vs pendant (ambitious) vs keychain
  (middle). Current lean: desk puck.
- **Memory integration.** OMNI-Memory lives in a separate repo. Is it a
  channel (connect via MCP) or a feature of the companion app (bundled)?
  Current lean: channel.
- **Monetization.** Hardware margin alone? Subscription for the companion
  app + cloud relay? Developer revenue share on the Brain SDK? Decide before
  v1 tape-out so BOM targets make sense.

---

## One contrarian commitment

The moat is **the body, not the ears**. Every company will have mics in
2027. Very few will have a curated library of executors that can reliably
act on your behalf. Spend most of the engineering budget on executors and
the MCP layer — not on fancier DSP, more LEDs, or a bigger speaker.

If we remember nothing else about this document in six months, remember
that sentence.
