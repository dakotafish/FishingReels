# Castline — System Primer

**Current state as of 2026-09-24, with updates on 2026-10-15** to droplets (§3),
the tower (§6), systemd (§7), commercials (§8) and the to-do list (§14).

Read this in full before touching anything.

This describes the system **as it exists now**, not how it got here. Older session
references are history and some are superseded. When they conflict with this
document, this wins. **When this conflicts with the live server, the server wins**
— verify before asserting.

Items marked **VERIFY** are believed but not confirmed.

---

## 1. What Castline is

Live fishing tournament broadcasting. An angler streams from a phone on a boat;
a server composites graphics and commercials onto the feed and pushes it to the
angler's own YouTube channel.

- **Dylan** builds and operates it.
- **Dave** is the client funding it: a former pro angler who sponsors anglers.
  Business-savvy, not technical. Tends to promise capability ahead of the build.
- The product name is **Castline** — only the C capitalised.

Proven live: NPFL, Lake Dardanelle, Sept 16–18 2026, ~10 hours/day, bonded
cellular from a boat.

---

## 2. The signal path

```
Angler phone (Moblin)
  → SRTLA bonded cellular → ingest.castline.tv:5000
  → srtla.service (reassembly)
  → MediaMTX SRT :8890, path = angler name
  → tower (FFmpeg) reads 127.0.0.1:8890, composites
  → RTMPS → YouTube, angler's own channel
```

**A tower pulls from `127.0.0.1`, so it must run on the same droplet the angler
publishes to.** Angler placement and tower placement are one decision.

---

## 3. Droplets

*Updated 2026-10-15.*

| Box | Role | Spec | Notes |
|---|---|---|---|
| `Castline-build` | Persistent build and test box | 1 vCPU **shared**, ~2 GB RAM, 48 GB disk | Runs MediaMTX, srtla, replay, nginx. SSH alias `castline` on Dylan's Mac now points here. |
| `castline-control` (NYC3) | Old, larger build box | 2 vCPU shared, 120 GB | **Being retired.** No longer where DNS points. |
| Event/test droplet | Spun up for events or real-time tests, then destroyed | Dedicated CPU-Optimized | Built from a snapshot of `Castline-build`. Smallest CPU-Optimized plan offered in its region: 4 vCPU / 8 GB / 50 GB. |

- **`Castline-build` cannot run a tower in real time.** Measured 0.56x–0.69x
  speed, even at ~2% steal. Use it for scripts, reel builds, the offline harness
  and ingest testing only. Anything that must keep up with real time goes on a
  dedicated-CPU droplet.
- **Never stream from a shared box.** Steal on shared hardware reached 20%
  in October and caused the speed drops seen all season.
- A snapshot copies the hostname, so an event droplet's prompt still reads
  `Castline-build` until changed. Check the IP, or set it:
  `hostnamectl set-hostname castline-temp`.
- Log in as `ssh root@<ip>`. Without `root@`, ssh uses the Mac username and
  login fails.

### Snapshots

- A new droplet's disk must be at least as large as the snapshot's source
  disk. `Castline-build`'s 48 GB fits the 50 GB CPU-Optimized plan, so the old
  120 GB floor is gone as long as snapshots come from this box.
- Snapshots are per-region and **can be transferred** to other regions (takes time).
- Anything in `/root` and `/opt` at snapshot time is baked in, including tokens
  and env files with stream keys.
- **Drift is the real problem:** a fix made on an event droplet is lost when it's
  destroyed unless copied back to `Castline-build`. Commit on the build box
  first, then snapshot.
- **A powered-off droplet still bills.** Destroy it when done.
- Delete `/opt/commercials/synctest/` before any snapshot meant for tournaments.

### Git on the droplet

`/opt/commercials/bin/` is a git repo (branch `main`, since 2026-09-28). It tracks
the scripts only, not reels, spots, env files or the systemd unit. `.gitignore`
blocks env, key, oauth and backup files. Commit identity is set per repo; anyone
else working as root must set their own `user.name` / `user.email` first.
The repo exists only on the droplet; there is no remote yet.

---

## 4. DNS (Cloudflare)

| Record | Mode | Points at |
|---|---|---|
| `castline.tv`, `www` | Orange (proxied) | Website |
| `ingest.castline.tv` | **Grey** (DNS only) | Whichever droplet is live — `Castline-build` since 2026-10-01 |
| `api.castline.tv` | **Grey** (DNS only) | Whichever droplet is live |

- `ingest` **must stay grey** — SRT cannot traverse Cloudflare's proxy.
- `ingest` and `api` TTLs are **1 minute**. Switch both to the event droplet before
  an event, and back afterward. For a short test, point Moblin at the test
  droplet's IP instead of moving DNS.
- Cloudflare's editor has silently saved a TTL change while dropping an IP change.
  **Always confirm:** `dig +short ingest.castline.tv @1.1.1.1`
- `api` was plain HTTP at the time of writing; HTTPS was added in October (see
  `OAuth-Approval-Checklist.md`).

---

## 5. MediaMTX

Config: `/etc/mediamtx.yml`. Service: `mediamtx`. API: `127.0.0.1:9997`.

### Paths

| Path | `alwaysAvailable` | Purpose |
|---|---|---|
| `mike` | yes | Angler |
| `fred` | yes | Angler |
| `test` | yes | Testing |
| `live` | no | Legacy — **VERIFY** whether still used |

### `alwaysAvailable` — understand this before reasoning about anything

When no phone is publishing, the path serves `/root/slate.mp4` instead of going
empty. Consequences:

- **The tower runs, and the YouTube broadcast stays live, whether or not the
  angler is connected.** A `live` broadcast status does not mean the angler's
  video is flowing.
- **`"ready":true` in the paths list does not mean a phone is connected** — every
  `alwaysAvailable` path always reports ready.
- Dropouts (bridges, coverage holes) produce a brief grey stutter, then recovery.
  A 30-minute drop to slate did not end the broadcast.
- **The paths record the slate continuously**, even with no angler publishing.
  Every `alwaysAvailable` path grows the disk around the clock.

To know whether an angler is actually publishing, check that `bytesReceived`
climbs across two readings:

```
curl -s 127.0.0.1:9997/v3/paths/list | python3 -c "
import json,sys
for p in json.load(sys.stdin)['items']:
    print('%-8s ready=%s source=%s bytes=%s' % (p['name'], p.get('ready'), (p.get('source') or {}).get('type'), p.get('bytesReceived')))
"
```

`source=None` means no phone connected.

### Recording

```
record: yes
recordPath: /recordings/%path/%Y-%m-%d_%H-%M-%S
recordFormat: fmp4
recordSegmentDuration: 1h
recordDeleteAfter: 168h
```

- Measured ~860 MB per angler-hour while an angler is publishing (8.6 GB for a
  ~10-hour day). Slate recording is lower but nonzero and continuous.
- Recording **cannot simply be disabled** — clips are cut from it.
- Planned: shrink to a rolling ~15-minute window. Not yet done.

### Other

- HLS enabled on `:8888`. It must not be reachable from outside: it would expose
  every angler's raw feed with no auth.
- RTSP and WebRTC disabled.
- **Adding a named path requires a config edit and a restart, which interrupts
  every active stream.** Wildcard paths are planned.

---

## 6. The tower

`/opt/commercials/bin/tower.sh <angler> [--dry-run]`

Run it via systemd, not directly (see §7).

### Per-angler config

Sources `/opt/commercials/env/<angler>.env`, which must define:

```
SRT_PATH="mike"
STREAM_KEY="..."
LOWER_THIRD="/root/lower-third-mike.png"
```

All three are guarded with `:?` and fail loudly if missing. The angler name is
validated against `^[a-z0-9_-]+$`.

`SRT_PATH` and the env filename can differ — e.g. `derek.env` with
`SRT_PATH="fred"` streams on the `fred` path.

On `Castline-build`, only `castlinetest`, `mike` and `test` env files exist;
`dave.env` does not.

### Canvas and graphics

- Output canvas **1280×720, 30 fps**. YouTube's player may offer higher resolutions
  and warn about bitrate for 1440p — ignore it; the ingest is 720p.
- Inputs: SRT live feed, reel, `/root/CommercialBackground.png` (1280×720),
  `LOWER_THIRD` PNG (1280×130, overlaid at 0:590),
  `/opt/graphics/combined-plate.png` (268×132, at 996:16).
- Catch dots and weight are `drawtext` reading
  `/opt/graphics/catch/<SRT_PATH>/slot1–5.txt` and `weight.txt`, `reload=60`.
- **Image inputs use `-loop 1` and are read once at startup.** Replacing a PNG on
  disk has no effect until the tower restarts.

### Commercial breaks

*Updated 2026-10-15.*

```
CYCLE_SEC="705"          # a break every 11:45
BREAK_START_SEC="675"    # 11:15 content, then a 30s break
```

- **Rule:** `CYCLE_SEC / 15` must be **prime**, or some spots are never shown.
  705 / 15 = 47 slots, so any reel of 1 to 46 spots rotates fully. About 45
  breaks in a 9-hour day.
- `build-reel.sh` holds the same value (`BREAK_INTERVAL_SECONDS=705`,
  `BREAK_LENGTH_SECONDS=30`) for its rotation check. **Change both scripts together.**
- **Loop sizes are no longer constants.** `tower.sh` reads `total_frames` and
  `audio_samples` from the reel's JSON (`reels/dave.json` beside `dave.mp4`).
- **Startup check:** the tower decodes the reel once and **refuses to start** if
  the JSON is missing, lacks `audio_samples`, or disagrees with the file by even
  one frame or sample. An old-style reel must be rebuilt first.
- During a break: live feed as a 640×360 PiP beside the commercial as a 640×360
  PiP, over the background. Keyframes forced at break boundaries.
- Commercial audio is switched on and off in whole audio chunks, so up to ~20 ms
  can be cut at a break edge. Expected, not a fault.

### Encode

- libx264, `-b:v 5000k -maxrate 5500k -bufsize 20000k -g 60`. AAC 128k, 48 kHz, mono.
- Preset on `Castline-build`: `V_PRESET="ultrafast"` (seen in the script,
  2026-09-28). `veryfast` was tested on a destroyed event droplet.
- Output `rtmps://a.rtmps.youtube.com:443/live2/<key>`.
- `-loglevel error -stats`: the journal shows almost nothing during normal
  operation. Silence is not a fault.

### Testing switches (off unless set)

- `HARNESS_OUT=<file under /opt/commercials/synctest/> HARNESS_SECONDS=<n>` runs
  the real filter graph offline from a synthetic input.
- `TEE_OUT=<file under /opt/commercials/synctest/>` saves a local copy of a live
  broadcast alongside the YouTube stream (fragmented MOV, readable even if killed).
- `ENV_DIR`, `REEL`, `CYCLE_SEC`, `BREAK_START_SEC`, `REEL_FRAMES`, `REEL_SAMPLES`
  override values for tests. Defaults are production.
- Prove any script change with `tower.sh <angler> --dry-run` before committing.

### Measured CPU per tower

| Source | Preset | Cores | Notes |
|---|---|---|---|
| Real on-water footage | `ultrafast` | 1.29 | 4182 Kbps output |
| Real on-water footage | `veryfast` | 1.83 | 5450 Kbps output |
| Phone at a desk, 4 vCPU dedicated, Oct 12 | `ultrafast` | ~1.25 | Speed 1.01x, 0% steal |
| Slate only, same box | `ultrafast` | ~1.0 | Speed 1.02x |

Plan 1.25–1.5 cores per tower: 2 towers on a 4 vCPU box, about 4 on 8 vCPU.
`veryfast` visibly sharpens graphics; undecided whether it's worth the cost.
**Multiple simultaneous towers have never been measured.**

### Known gap: frozen, silent tower

If a tower's live input ends (it falls behind, MediaMTX restarts), the tower
keeps running and broadcasts a **frozen picture with no sound at all**, including
commercials, indefinitely. systemd doesn't restart it because it hasn't exited.
Seen on `Castline-build` on Oct 12, triggered by its slow CPU. Fix pinned for
later: make the tower exit so systemd restarts it — but first check whether
`setup-broadcast.sh` enables YouTube auto-stop, which could end the broadcast on
a restart.

---

## 7. systemd

`/etc/systemd/system/tower@.service` — a template; `%i` is the angler name.

```
systemctl start tower@mike
systemctl stop tower@mike
systemctl list-units 'tower@*' --no-pager
```

- `Restart=always`, `RestartSec=3`. A crashed tower is back within seconds.
- `StartLimitBurst=10` in `StartLimitIntervalSec=120`: after 10 failures in 2
  minutes, systemd gives up until restarted by hand. A long MediaMTX outage
  could hit this.
- **Do not `systemctl enable`** — towers would start at boot and push the slate to
  YouTube unprompted.
- A deliberate `stop` shows as `failed` (FFmpeg exits 255). Cosmetic.
- Other services: `mediamtx`, `srtla`, `replay`, `nginx`.
- The unit file is outside git.

---

## 8. Commercials

*Rewritten 2026-10-15. Full detail in `Commercial-Audio-Drift-Fix-2026-10-12.md`.*

`/opt/commercials/`: `incoming/` (sponsor originals), `conformed/`,
`manifests/dave.json`, `reels/dave.mp4` + `dave.json`, `bin/`, `synctest/`
(test tools only).

- **Current reel: Miller Tech, Expos, Progressive**, in that order. 3 spots,
  1,350 frames (45 s), exactly 2,160,000 audio samples. Miller Tech and Expos
  are silent; Progressive is narrated.
- One reel shared across all anglers — Dave owns the sponsor relationships.
  `tower.sh` points every angler at `reels/dave.mp4`.
- **Audio drift is fixed.** Every spot lands within ~5 ms of its video,
  verified offline over 120 loops and on a real tower with a phone.
- Backups of the pre-fix reel, manifest and conformed spots are in `reels/old/`
  and `conformed/old/`.

### Pipeline

1. **`conform-spot.sh <input> <output>`**: rejects a spot that isn't 15 s (±0.25 s)
   or 16:9; produces exactly 450 frames at 1280×720, 30 fps. Spots with real
   audio are leveled to **-24 LUFS** with one fixed gain (true peak capped at
   -2 dBTP). Silent spots are untouched.
2. **`build-reel.sh <angler>`**: reads the manifest, checks each spot, simulates a
   full day to prove every sponsor rotates into view, then joins the video by
   stream copy and the audio as **PCM, each spot padded to exactly 720,000
   samples**. The reel is a MOV container named `.mp4`. It refuses to save a reel
   off by one frame or one sample, and writes `total_frames` and `audio_samples`
   to `reels/<angler>.json`.
3. **`tower.sh`** reads those counts and checks the reel at startup (§6).

### Adding a commercial (build box, between broadcasts)

1. Copy the sponsor file into `incoming/`.
2. `conform-spot.sh incoming/<file> conformed/<name>.mp4`
3. Back up `reels/<angler>.mp4` and `.json` into `reels/old/` with a date.
4. Add the spot to `manifests/<angler>.json` (`file`, `sponsor`, `added`, `audio`).
5. `build-reel.sh <angler>` — must end with `REEL BUILT`, exit 0.
6. `systemctl restart tower@<angler>`

- **Never rebuild a reel while its tower is broadcasting** — it overwrites the
  file the tower is reading.
- 30 s spots are rejected; ask for a 15 s cut. A 30 s break would usually cut a
  30 s spot in half.
- Memory cost is roughly 155 MB per reel spot per tower (estimate).

### Open commercial items

- Commercial volume setting in the tower, tuned against real fishing audio.
  A desk test measured live phone audio at about -35 LUFS against ads at -24.
- Review the output limiter's auto-level (lifts all audio ~0.45 dB).
- Per-angler reels.

---

## 9. Replay server

`/opt/replay/server.js`, Node, service `replay`. Reached through nginx at
`http://api.castline.tv/api/...`

- **Tuned timing constants live in this file. Edit in place; never replace it
  wholesale.** A past session lost them that way.
- Angler list is a hardcoded `ANGLERS` map.
- Writes the overlay files the tower reads, in `/opt/graphics/catch/<angler>/`.

Key routes:

```
POST /api/day/reset?angler=mike     # clears catch count and weight
GET  /api/weight/top5?angler=mike
GET  /api/anglers
GET  /api/clips?angler=mike
GET  /api/clip-count?angler=mike
GET  /api/srtconns
```

Also `/count/set`, `/count/increment`, `/weight/add`, `/weight/reset`,
`/catch/fisherman`, `/export-clips`. **No way to correct a single mistyped
weight** — only reset and re-add.

### Clips

- Cut from MediaMTX recordings on catch.
- `/recordings/clips/<angler>/catch_<angler>_fisherman_<ISO-UTC>.mp4`
- **3 minutes, ~48.5 MB each.** Timestamp is UTC (Eastern + 4h).
- No weight in the filename.
- Timing misses are behavioural: the angler logs the catch late.

### Button page

`http://api.castline.tv/catch.html?angler=<SRT_PATH>` — keyed by path, not identity.
Progress pips are hidden (CSS `#bag { display:none; }`); the weight screen
appearing is the angler's confirmation.

---

## 10. YouTube and OAuth

### Setup

- Google Cloud project **"CastLine Test"**, OAuth app in **Testing mode**.
- Client type: **TVs and Limited Input devices** (device flow).
- Test users: capped at 100, **slots are permanent** even if removed.

### Where things live

| File | Contents |
|---|---|
| `/root/.castline-oauth` | `CID`, `CSEC` — client credentials. Don't expire. |
| `/root/.oauth-<angler>.json` | Refresh token. **Expires after 7 days.** |
| `/opt/commercials/env/<angler>.env` | `SRT_PATH`, `STREAM_KEY`, `LOWER_THIRD` (600) |
| `/opt/commercials/env/<angler>.channel` | Channel ID, stream ID, title (644) |
| `/opt/commercials/env/<angler>.broadcasts` | Log of broadcasts created |

**As of 2026-09-24, every refresh token on the box had expired.** Stream keys
still work.

### Scripts

```
onboard-angler.sh <angler> [srt-path] [--force]
setup-broadcast.sh <angler> create --title "..." [--description "..."] [--start "..."] [--privacy public|unlisted|private]
setup-broadcast.sh <angler> create-event --name "..." --date YYYY-MM-DD --time HH:MM [--days 3]
setup-broadcast.sh <angler> status
setup-broadcast.sh <angler> retitle <broadcast-id> "new title"
```

`onboard-angler.sh` runs the device flow: the angler goes to `google.com/device`
on their phone and types a code read to them over the phone. The script stops to
**have the operator confirm the channel title** — keep that stop.

`status` prints the refresh token's remaining life. Use it as the first check of
any session.

### Rules learned the hard way

- **A stream key does not exist until the angler opens YouTube Studio → Go Live →
  Stream tab.** Enabling live access alone creates nothing. Proven directly.
- Enabling live streaming takes **24 hours**.
- **Stream keys never expire.** Only the refresh token does.
- Cameras/hardware encoders create their own stream objects; a channel may list
  several and no default.
- **Never call `liveStreams.update`** — caused a two-hour outage in August.
- `liveBroadcasts.update` **replaces the whole snippet**. `retitle` reads first to
  preserve `scheduledStartTime`.
- **Create the broadcast before starting the tower.**
- A broadcast survives at least a minute of no video. **If a tower dies mid-day,
  just restart it.** Don't create a new broadcast.
- A completed broadcast is spent; each stream needs a new one.
- Repeated consents on one account can invalidate older refresh tokens.

### Known script bugs

- `onboard-angler.sh` checks for the **env file** to decide an angler is onboarded,
  so a placeholder env file (e.g. `fred.env`) blocks it. Delete it or use `--force`.
- `onboard-angler.sh` writes `LOWER_THIRD` as the blank PNG, so **every
  re-onboarding resets the graphic** and must be fixed by hand.

---

## 11. Moblin (angler phones)

- Moblin URL: `srtla://ingest.castline.tv:5000?streamid=publish:<SRT_PATH>`
- Use the hostname for real streams. A raw IP is only for a deliberate test
  against a specific droplet — change it back afterward.
- Browser home: the angler's `catch.html` URL.

### Settings delivery

- `.moblinsettings` is a **ZIP containing `settings.json`** — a full, destructive
  replacement. Preferred, because it removes stale stream entries.
- Hosted at `http://api.castline.tv/onboard/…`. **iOS shows an "unsecured
  website" warning on plain HTTP and silently waits for the user to tap Keep.**
  HTTPS fixes this.
- **Do not use Google Drive** for delivery — it breaks the download on iOS.
- Current file contains two dead browser widgets pointing at the retired `castline-control` droplet
  (`weight-overlay.html`, `catch-counter-animated.html`) and an `/api/location`
  reference. Harmless; remove during cleanup.
- Deep links (`moblin://`) are non-destructive and can't carry RealtimeIRL, scene
  widgets, or SRT tuning beyond latency.

### Phone reliability

- **StandBy mode** backgrounds Moblin when the phone is plugged in and landscape,
  killing both bonded links at once. Mike then hard-reset the phone mid-stream,
  which corrupted settings. Fix: StandBy off, Auto-Lock Never, Focus mode on.
- Overheating is real but separate — a 30-minute drop on Sept 18 was an
  unplugged cooling fan in 100°F sun.

### Untested

`moblin_assistant` (Python, MIT) — a remote-control server the phone connects to,
with `go_live`, `end`, and an events stream. Moblin's remote control may now
support **importing settings**. Could solve settings delivery and tower lifecycle
without forking Moblin.

---

## 12. Daily operation

### Morning

```
ssh castline-temp
bash /opt/commercials/bin/setup-broadcast.sh mike status        # token check
curl -X POST "http://api.castline.tv/api/day/reset?angler=mike"
bash /opt/commercials/bin/setup-broadcast.sh mike create --title "..." --description "..."
# angler starts Moblin
systemctl start tower@mike
bash /opt/commercials/bin/setup-broadcast.sh mike status        # expect live + OK
```

### Monitoring

```
ps -o %cpu=,etime= -C ffmpeg        # lifetime avg per tower; 129 = 1.29 cores
top -bn1 | grep '^%Cpu'             # whole box; st = steal
vmstat 1 10                         # st = steal, second-to-last column
```

`speed=` must stay at 1.0x. Below that the tower falls behind and the input
eventually drops.

### End of day

```
systemctl stop tower@mike
```

### Pre-flight, the day before

Each angler goes live for 30 seconds while you watch `bytesReceived` climb.
**"I installed it" is not verification** — trusting it cost day 1 of the tournament.

### Teardown of an event droplet

1. Copy clips off: `scp -r castline-temp:/recordings/clips/mike ~/Desktop/`
2. Confirm the copies play.
3. Copy back any file changed on the event box (`find ... -newermt`).
4. Point `ingest` and `api` back to `Castline-build`.
5. Destroy.

---

## 13. Safety habits

- **Never print the full FFmpeg command.** It ends with the stream key.
  `pgrep -af ffmpeg` exposes it. Use `systemctl is-active`, or `cut -c1-60`.
- Keep a `grep` on any dry run: `tower.sh mike --dry-run | grep ...`
- Back up token files off the droplet. They're the only artifact that can't be
  regenerated without the angler on the phone.
- Never paste a stream key into a chat, ticket, commit or shared doc.
- Never run the same angler's tower on two boxes at once — same stream key.

---

## 14. Schedule and direction

- **Walleye Slam: Oct 17 – Nov 29, 2026.** Six weeks; anglers fish at will; the
  single biggest walleye wins. Anglers were told they could go live whenever
  they want — **that capability does not exist.** Realistic offer: streaming by
  arrangement (angler texts the night before; Dylan starts and stops the tower).
  Production OAuth won't land in time; workaround is pre-creating a batch of
  broadcasts per angler in one onboarding session.
- The February 2027 tournament is off. A single-weekend senior tournament is
  planned, date undecided.
- Longer-term direction is in `Architecture-Direction.md`.

### To-do order (as of 2026-10-15)

1. Golden image rebuild (small disk) — **largely done**: `Castline-build` is the
   48 GB base. Remaining: take a fresh snapshot of it.
2. HTTPS on `api.castline.tv`
3. Minimal website → submit for OAuth production approval
4. Test `moblin_assistant`
5. Wildcard MediaMTX paths
6. Rolling recording deletion
7. Angler data store
8. ~~Audio drift~~ — **done 2026-10-12.**

Also pinned from the audio work: tower recovery when its input ends (§6),
commercial volume against real fishing audio, a 3–4 tower load test on a
dedicated box, per-angler reels.
