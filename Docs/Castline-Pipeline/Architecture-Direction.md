# Castline — Architecture Direction

**Written 2026-09-19, after the NPFL Lake Dardanelle tournament.**

Purpose: a shared picture of where the platform is heading, so future sessions
don't re-derive it. This is direction, not commitment — most of it is unbuilt.

---

## Where we are

A working single-operator tournament system. Dylan starts towers by hand, one
angler at a time, on a day he knew was coming. Proven live over three tournament
days at ~10 hours each.

Current shape: **one droplet runs everything** — MediaMTX, towers, `server.js`,
nginx. Config lives in files. Anglers exist as env files and a hardcoded map in
`server.js`. Machines are built from a golden snapshot.

That shape works for 2–4 anglers on a scheduled event. It does not survive
at-will streaming or 145 anglers.

---

## Where we're heading

### The schedule, as of 2026-09-24

**The February 2027 tournament is no longer the plan.** There will be a single
weekend senior tournament instead — Dave has not set the date.

**Walleye Slam: October 17 – November 29, 2026.** Six weeks. Anglers catch the
biggest walleye they can, fishing as often as they like; only the single largest
fish scores.

### Managing expectations with Dave

Dave has been telling walleye anglers they can go live whenever they want. That
capability does not exist. He is promising functionality ahead of the build, and
when the gap appears it lands on Dylan, not him.

**The reframe that helps:** the constraint isn't how many anglers, it's that
someone has to start and stop each stream. So the question to put to Dave is not
"how many guys want to stream" but **"how many stream-days across six weeks, and
can they tell me the night before."** Four anglers streaming six times each is 24
stream-days — workable. Twenty anglers deciding spontaneously is not.

Give Dave something concrete he *can* promise rather than leaving him to
improvise.

### Running the October Slam on what exists

**Production OAuth will not land in time.** Google's review takes weeks at best,
and the website it depends on doesn't exist yet. Plan the Slam assuming Testing
mode and the 7-day refresh-token expiry.

**The workaround that makes this feasible:** OAuth is only needed to pull a stream
key and to create broadcasts. **Stream keys never expire.** So in a single
onboarding session per angler, pull their key *and* pre-create a batch of
broadcasts (say 10) spread across the six weeks, with auto-start enabled and
generic titles. After that, **streaming requires no OAuth at all** — the token can
expire and nothing breaks.

That removes the hardest constraint. What remains is starting and stopping towers.

**The realistic offer: streaming by arrangement.** The angler texts the night
before; Dylan starts their tower in the morning and stops it when they're off the
water. No new code, no automation layer, no production OAuth.

**Unknowns to test before October 17:**
- Does an unused scheduled broadcast survive six weeks, or does YouTube reclaim
  it?
- Does pre-creating many upcoming broadcasts on one channel cause problems? It is
  known to break the channel-based page embed.
- Retitling requires a live token, so plan on generic titles.

**Capacity limit:** 4 towers per 8 vCPU box at `ultrafast`. Concurrency, not
roster size, is the number that matters.

### The three prerequisites

For everything beyond the October Slam. Nothing else starts sensibly until these
exist:

1. **Production OAuth approval** — removes the 7-day refresh-token expiry, which
   is a hard wall for any multi-week event (20 anglers × 6 weeks ≈ 120 re-consent
   phone calls). Calendar time more than work time. Requires a website with a
   homepage, privacy policy, and HTTPS.
2. **Wildcard MediaMTX paths** — adding an angler currently means a config edit
   and a restart that interrupts everyone streaming. Also forces the
   `alwaysAvailable` decision for on-demand streaming.
3. **Angler data store** — replaces the hardcoded `ANGLERS` map in `server.js`.

---

## The control layer

The largest single build remaining, and the thing that turns Castline from a
system Dylan operates into a platform that runs without him.

### Why it's needed

A tower pulls from `127.0.0.1`, so **it must run on the same box the angler
publishes to.** Angler placement and tower placement are one decision, and
something has to track it. Today that something is Dylan's memory.

### Two versions, very different sizes

**Cheap version — fat droplets, thin control.** Each droplet keeps its full stack.
The control layer is a registry of which angler is on which box, settings-file
generation that fills in the right ingest hostname, and remote command execution
(SSH). Weeks, not months. Scales fine to ~20 anglers across 4–5 boxes.

**Real version — thin droplets, central control.** API and database in the middle;
droplets become transcode workers that are told what to do. Anglers are records,
not config files. Catch and weight state lives centrally. This is the 145-angler
and at-will architecture. Months, and it touches almost everything —
`server.js` stops writing files locally, towers read state differently,
onboarding becomes a web flow.

### The next useful increment (not the whole layer)

**Generate `.moblinsettings` files.** `onboard-angler.sh` already writes an env
file; having it also write that angler's settings file with the correct ingest
host, streamid, and catch-button URL would remove the failure that cost day 1 of
the tournament. Days, not weeks.

Do it by **direct file generation**, not deep links — `.moblinsettings` is a ZIP
containing `settings.json`, so every field is available. Deep links cannot carry
RealtimeIRL, scene widgets, or SRT tuning beyond latency. Use Mike's known-good
file as the template and parameterise the per-angler values.

---

## Multiple droplets

### DNS

One hostname points at one machine. Scaling means **more hostnames**, not smarter
DNS: `ingest1.castline.tv`, `ingest2.castline.tv`, each an A record for a
different droplet, with each angler's settings file naming their assigned box.

**Multiple A records on one hostname will not work.** DNS round-robin and
Cloudflare's load balancer distribute connections without knowing which droplet
is running an angler's tower. An angler could land on the wrong box and it would
fail silently.

`ingest` must stay grey-cloud — SRT cannot traverse Cloudflare's proxy.

### `api` is separable in principle, coupled in practice

The API is a control plane and doesn't need to be co-located with towers. But
today `server.js` writes catch and weight files directly to
`/opt/graphics/catch/<angler>/` on the same machine the tower reads them from.

Splitting them means either the API writing to the right droplet, or towers
reading state over the network. **Defer this** — it's a real architectural
decision and the coupled version works until it doesn't.

Near-term: each droplet runs its own full stack, with numbered ingest hostnames.

---

## Machine provisioning

### Snapshots are a dead end for a fleet

Snapshots are **created per-region** and must be transferred before they can
build a droplet elsewhere (NYC3 has no CPU-Optimized plans, so every event
droplet needs a different region). They carry a **minimum disk size** from the
source partition regardless of contents.

The deeper problem is **drift**. A snapshot is an opaque blob. Fixes made on a
live box have to be remembered and carried back or they're lost.

### Provisioning script replaces it

Install MediaMTX, srtla, Node, nginx, FFmpeg; pull configs and scripts from a
repo. Reproducible, region-agnostic, disk-size agnostic, no drift, and it doubles
as documentation of what the system actually is. DigitalOcean runs it at droplet
creation.

Realistic spin-up: **under 10 minutes**, probably ~5, provided FFmpeg comes from
apt or a static binary rather than being compiled. Add a verification pass — a
script can complete with something quietly missing in a way a snapshot can't.

### The sequence

The golden-image rebuild is **a step toward this, not a detour**: rebuild small,
take the inventory, turn the inventory into a script, stop snapshotting.

---

## Droplet strategy

**Persistent build box: cheap and shared.** Steal only matters when something is
time-critical. Building, editing, and serving a web page don't care.

**Testing and events: dedicated, spun up and destroyed.** Steal is confirmed as
the cause of the speed drops and stutters seen on shared hardware — zero steal
across the entire tournament on the dedicated 8 vCPU box.

**Never stream from the shared box.**

### Capacity, measured

| Preset | Cores/tower | Towers on 8 vCPU (recommended) |
|---|---|---|
| `ultrafast` | 1.29 | 4 |
| `veryfast` | 1.83 | 3 |

Headroom is needed for MediaMTX ingest, srtla, recording, the replay server,
nginx, unsynchronized commercial-break filter spikes, and concurrent clip cuts.
At 100% there is no graceful degradation — every stream stutters at once.

**Two simultaneous towers have still never been run with measurement.** Worth a
synthetic four-tower test before relying on the number.

---

## Session automation (the at-will piece)

Only needed for the Walleye Slam shape. Not needed for scheduled tournaments.

**Starting:** MediaMTX can trigger a script on publish. An angler starting Moblin
fires token refresh → broadcast create → bind → tower start. All three already
exist as working scripts.

**Ending is the harder half.** A bridge produces the same disconnect signal as an
angler going home. The distinguisher is what happens *after*: Moblin retries every
3 seconds after a dropout, and not at all after Stop. So a grace period doesn't
just tolerate bridges — it *identifies* Stop. Somewhere in the 10–20 minute range,
plus an absolute session cap (~14 hours) as a backstop.

**`moblin_assistant` may make this much easier.** Its `go_live` and `end` commands
control the phone from the server, and its events stream gives the phone→server
signal directly. Untested — one afternoon would answer it.

**Don't add an "I'm done" button for the angler.** They're heading to a weigh-in;
the stream is the last thing on their mind.

---

## The Moblin fork question

Under consideration for three reasons: remote settings delivery, tower lifecycle
on Go Live/Stop, and enforcing StandBy/Auto-Lock in code.

**Test `moblin_assistant` first.** Moblin's remote control capability list now
includes "Import settings" — if that pushes a full config, and `go_live`/`end`
work reliably, two of the three reasons disappear and the fork probably isn't
worth it.

A fork means Apple review, distribution to 20+ non-technical people (TestFlight
expires builds every 90 days), and merging upstream Moblin changes forever.

---

## Summary of direction

| Area | Today | Heading toward |
|---|---|---|
| Machines | Golden snapshot, manual | Provisioning script, repo-driven |
| Persistent box | Shared, streams from it | Shared build box only |
| Event boxes | Spun up by hand | Spun up on demand, eventually automatic |
| Anglers | Env files + hardcoded map | Data store |
| MediaMTX paths | Named, restart to add | Wildcard |
| Settings files | Hand-built, hand-delivered | Generated per angler, pushed remotely |
| Tower lifecycle | `systemctl start` by hand | Triggered on publish, ended by grace period |
| OAuth | Testing mode, 7-day expiry | Production approved |
| Scale | 1–2 anglers, one box | 20+ across several boxes |
| Ingest DNS | One hostname | Numbered per droplet |
