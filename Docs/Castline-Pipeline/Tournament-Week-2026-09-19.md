# Tournament Week Session Reference — 2026-09-19

**NPFL, Lake Dardanelle, Arkansas. September 16–18, 2026.**

*History document. Where it conflicts with `System-Primer.md`, the primer wins
(for example, the commercial cycle here is 615 s; it is now 705 s).*

**Headline: the platform ran a real three-day tournament. Day 2 was a flawless
10-hour on-water stream. Day 1 was lost to a settings-file delivery problem that
never touched the pipeline. Fred never streamed.**

Two new scripts were built this week that remove almost all manual API work:
`onboard-angler.sh` and `setup-broadcast.sh`. Towers now run under systemd with
per-angler config.

---

## 1. The three days

### Day 1 (Sept 16) — lost, not to the pipeline

Mike had an outdated `.moblinsettings` file and could not get the new one
installed over the phone. Called the day; he streamed directly to Facebook
through their app instead.

**Nothing in the transcode pipeline failed.** The tower, broadcast automation,
OAuth flow, and graphics were all working. The failure was entirely in getting a
settings file onto a phone.

Root causes, in order of discovery:
1. Mike said he had installed the new file. He had not.
2. Google Drive was used for delivery — a path never tested. iOS wants to open
   Drive files in the Drive app rather than download them.
3. Self-hosting the file worked, but iOS now shows an "unsecured website" warning
   on plain HTTP and silently waits for the user to tap **Keep**. The July finding
   that plain HTTP works end-to-end has expired.

### Day 2 (Sept 17) — the proof

Full day, `ultrafast`, **no dropouts whatsoever**. Passing under low bridges
produced a brief stutter to grey and then instant full recovery on the other
side. `alwaysAvailable` behaved exactly as designed.

### Day 3 (Sept 18) — `veryfast` test

Ran the preset experiment. Went well. One 30-minute drop to slate: **Mike's
cooling fan came unplugged and the phone overheated and powered off** in ~100°F
direct sun. Mechanical cause, confirmed by Mike.

### Fred never streamed

His YouTube channel was never approved for live streaming and his Starlink was
not set up in time. `fred.env` still holds the placeholder key.

**Consequence: two simultaneous towers have still never been run with real
measurement.** Derek's test on the 12th worked but produced no CPU figures.

---

## 2. Measurements — the numbers that matter

### Per-tower CPU, real on-water content

| Preset | CPU (lifetime avg) | Cores | Output bitrate |
|---|---|---|---|
| `ultrafast` | 129% over 5 hours | 1.29 | 4182 Kbps |
| `veryfast` | 183% over 83 min | 1.83 | 5450 Kbps |

`veryfast` costs ~40% more CPU. Bitrate climbed 30% and now presses against the
5500k `maxrate` ceiling — meaning **`veryfast` is bitrate-limited, not
CPU-limited.** It would use more if allowed.

Visual result: more sharpness, especially in graphics. **Undecided whether the
CPU cost is worth it.** `superfast` has not been tested and sits between the two.

### Steal — hypothesis confirmed

Zero steal across the entire event on the dedicated 8 vCPU box. The speed drops
and stutters seen all season on the shared NYC3 droplet are consistent with steal.

### Capacity on 8 vCPU

At `ultrafast` (1.29 cores/tower), 8 cores divides to ~6 towers. **Run 4.**

Headroom is needed for: MediaMTX handling multiple SRTLA ingests, srtla
reassembly, recording to disk, the replay server, nginx, commercial-break filter
spikes landing unsynchronized across towers, and concurrent clip cuts during a
good bite. At 100% there is no graceful degradation — every stream stutters at
once.

At `veryfast` (1.83 cores/tower), that drops to ~3.

### Storage, measured

- Recording: **~860 MB per angler-hour** (8.6 GB for Mike's ~10-hour day)
- Clips: **48.5 MB each** at the 3-minute clip length
- 20 catches/day × 4 anglers ≈ 4 GB/day of clips

### Infrastructure usage, this tournament

69 hours on the 8 vCPU CPU-Optimized droplet, plus NYC3 running alongside the
whole time, plus snapshot storage. DigitalOcean usage figures lag by about a
day — initial reading of 45 hours settled to 69.

---

## 3. What was built

### `onboard-angler.sh`

Runs Google's OAuth **device flow** for one angler and writes their config.

```
onboard-angler.sh <angler> [srt-path] [--force]
```

Sequence: load client creds → check the MediaMTX path exists → request device
code → print code to read aloud → poll until approved → save refresh token →
**confirm channel title with the operator** → list streams and pick → write
`<angler>.env`, `.channel`, and the token file, all mode 600.

The channel-confirmation stop is deliberate and should stay. It is the checkpoint
that catches a wrong-account or Brand-Account approval while the angler is still
on the phone.

### `setup-broadcast.sh`

```
setup-broadcast.sh <angler> create --title "..." [--description "..."] [--start "..."] [--privacy public|unlisted|private]
setup-broadcast.sh <angler> create-event --name "Mike Quinlin" --date 2026-09-16 --time 07:00 [--days 3]
setup-broadcast.sh <angler> status
setup-broadcast.sh <angler> retitle <broadcast-id> "new title"
```

Creates a broadcast, binds it to the angler's stream, enables auto-start and
auto-stop, **reads the binding back to verify**, logs the broadcast ID, and prints
the watch URL. Times are entered in Eastern and converted to UTC internally.

`retitle` reads the current snippet before writing, because
`liveBroadcasts.update` **replaces the whole snippet** — sending a title alone
clears `scheduledStartTime`. Verified working: start time survived.

Every run prints the refresh-token countdown, which is the single most useful
pre-flight number.

### `tower@.service` — systemd templating

```ini
After=network-online.target mediamtx.service srtla.service
ExecStart=/bin/bash /opt/commercials/bin/tower.sh %i
Restart=always
RestartSec=3
```

`systemctl start tower@mike`. One unit file serves every angler.

Verified: killing the FFmpeg process produced a new PID and `NRestarts=1` within
5 seconds.

**Do not `systemctl enable`** — that would start towers at boot and push the slate
to YouTube unprompted.

Known cosmetic issue: a clean `systemctl stop` reports as `failed` because FFmpeg
exits 255 when interrupted. Fix is `SuccessExitStatus=255` in `[Service]`.

---

## 4. `tower.sh` changes

### Per-angler config

`SRT_PATH` and `STREAM_KEY` now come from `/opt/commercials/env/<angler>.env`.
The script takes the angler name as `$1`, validates it against `^[a-z0-9_-]+$`,
and sources the matching env file.

**The hardcoded `SRT_PATH="mike"` line had to be deleted.** Leaving it would have
made every angler's overlays read Mike's catch directory.

### `LOWER_THIRD` moved to env files

Previously hardcoded — every angler would have shown Mike's name and sponsors.
Now `LOWER_THIRD` is required in the env file, with a `:?` guard that fails loudly
if missing.

`onboard-angler.sh` writes `/root/lower-third-blank.png` as its default. **This
means every re-onboarding resets the graphic to blank and must be corrected by
hand.** A better default would be `/root/lower-third-<angler>.png`.

### Commercial cycle (superseded — now 705 s)

At the time: `CYCLE_SEC="615"`, `BREAK_START_SEC="585"`. The rule then was that
`CYCLE_SEC` must be a multiple of the 15 s spot length and not a multiple of the
reel length. The current rule (cycle ÷ 15 must be prime) is in the primer.

### Bug found and fixed: `${CONTENT_O}`

A line referenced `${CONTENT_O}` instead of `${CONTENT_ON}`, expanding to an
empty string so the commercial audio's mute expression was `enable=''`. Invisible
while both spots were silent; would have misbehaved the moment a narrated spot
returned. **Fixed.**

---

## 5. OAuth — the device flow works, and the findings

### PROVEN: enabling live access does NOT create a stream key

Tested directly on a channel with live streaming enabled and 24 hours elapsed,
never opened in Studio:

```json
{ "pageInfo": { "totalResults": 0 }, "items": [] }
```

No error. Zero streams. After opening **YouTube Studio → Go Live → Stream tab**,
the onboarding ran through successfully.

**This is now a required pre-onboarding step for every angler.** Ask them to open
the Stream tab and read back the last four characters of the key.

### Camera-created stream objects

Derek's channel listed **five stream keys, all created by an Insta360 camera**,
with no default among them. Hardware encoders create their own stream objects.

Picking any of them works structurally — the key and the stream ID both come from
the same pick, so they always match. Whether camera-created streams persist the
way a channel default does is **unknown**. Test each angler's stream live before
the event rather than trusting a key.

### The 7-day clock

Testing mode expires refresh tokens after 7 days. `refresh_token_expires_in`
appears in every refresh response and is printed by `setup-broadcast.sh`.

**This is the hard blocker for any multi-week event.** Production approval
removes it.

### Repeated consent invalidates older tokens

Google limits refresh tokens per client/user pair. If an older identity's token
turns out dead after several consents on one account, this is why.

---

## 6. Moblin — settings delivery

### The delivery problem is the real problem

Day 1 was lost to it. The chain that fails: angler must download a file, find it
in the Files app, and import it — while an iOS security warning silently blocks
the download partway.

`.moblinsettings` is a **full destructive replacement** (ZIP containing
`settings.json`). That is what is wanted when an angler's existing state is
unknown and stale stream entries could be mistapped.

### FINDING: remote control may now push settings

Moblin's remote control capability list now includes **"Import settings"**,
alongside status, scene, mic, bitrate, zoom, gimbal, scoreboards, and replays.
**Not yet verified.**

### FINDING: `moblin_assistant` CLI exists

`pip install moblin_assistant` — MIT licensed, a single Python file.

```
moblin_assistant run --password <password>
moblin_assistant go_live
moblin_assistant end
moblin_assistant set_scene Back
moblin_assistant events        # JSON per line
```

Also exposes `ws://localhost:2345/events` and a preview at
`http://localhost:2345/preview`.

**`go_live` and `end` are the tower-lifecycle problem solved from the server
side.** The events stream is the phone→server signal.

Caveats: small project, one developer, version 0.12.x. Small enough to read
entirely in an afternoon.

**The remote-control connection ships inside the settings file** (the schema
accepts a `remoteControl` block with `streamer{enabled, url}` and a password), so
the angler does nothing extra.

---

## 7. Corrected: the StandBy theory

Previous sessions attributed recurring stream loss to **thermal** failure. Mike's
actual account:

iPhones plugged in and resting in landscape eventually enter **StandBy mode**.
This backgrounds Moblin, **killing both bonded links simultaneously**. Mike could
not exit StandBy without removing the phone from the tripod, so he hard-reset the
phone **mid-stream — which is what corrupted the Moblin settings.**

**Separately**, day 3's 30-minute drop *was* genuine overheating, with a
mechanical cause.

### Fix

- Settings → StandBy → off
- Auto-Lock → Never
- Do Not Disturb / Focus so calls and notifications cannot background the app

The root cause was never reproduced independently.

---

## 8. Clips and the replay system

**Worked well.** Per-angler separation confirmed.

Naming: `catch_mike_fisherman_2026-09-18T17-46-55-642Z.mp4` — prefix, angler id,
source (`fisherman` vs the retired OBS observer button), and a UTC ISO-8601
timestamp with colons replaced by hyphens. **No weight in the filename.**

Clips live in `/recordings/clips/<angler>/`.

**Timing is a behavioural problem, not a technical one.** One clip was perfectly
aligned. The next missed the catch because the angler logged it late. No offset
value fixes this.

---

## 9. Corrections logged

Things asserted this week that were wrong:

| Claim | Reality |
|---|---|
| "No ingestion streams — live streaming may not be enabled (24hr wait)" | A script message asserting a cause it had not verified. The real cause is that no stream object exists until Studio's Stream tab is opened. |
| "Could not refresh the access token — it may have expired" | The `jstdin` helper passed the Python program *through stdin*, consuming the JSON. Every call returned empty. Token was fine. |
| Deep links solve settings delivery cleanly | They are non-destructive (append/merge), cannot carry SRT tuning beyond latency, and the in-app creator exposes less than the URL parser accepts. |
| The duplicate-broadcast guard was correct | It checked whether a broadcast was *logged* for today, not whether one was still *usable*. Now queries `lifeCycleStatus`. |
| `onboard-angler.sh` correctly detects an onboarded angler | It checks for the env file, which exists as a placeholder. Should check the token file. |
| Backups are interchangeable with snapshots | Backups die with the droplet, cannot be downloaded, cannot be region-replicated, and run on DigitalOcean's schedule. |
| Deleting recordings shrinks the snapshot's minimum disk | The floor comes from the *partition size*, not contents. |
| `pgrep -af ffmpeg` is a safe diagnostic | The full FFmpeg command line ends with the stream key. Use `systemctl is-active` or `cut -c1-60`. |
| Plain HTTP file downloads work on iOS (July finding) | Now blocked by an "unsecured website" warning that silently waits for a **Keep** tap. |

---

## 10. Smaller / deferred items from this week

- `SuccessExitStatus=255` in `tower@.service`
- Fix `onboard-angler.sh` to check the token file, not the env file
- Default `LOWER_THIRD` to `/root/lower-third-<angler>.png`
- Pause automatic security updates during events
- Test `superfast` — may get most of `veryfast`'s benefit at lower CPU
- Admin page for controlling the catch graphic, plus more controls on the
  angler's own page
- Weight correction routes (`/weight/undo-last`, remove-specific-fish)
- Alpha channel bug: a genuine RGBA PNG composites as a black rectangle. Likely
  fixed by forcing `format=rgba` before the overlay.
- Speedometer — discretionary
- Moblin fork — **only if `moblin_assistant` testing fails**

Lighter alternatives for at-will events that run on what already exists:
scheduled streaming windows, a streaming subset of anglers with the rest
reporting catches only, or weigh-in/leaderboard only with no boat video.

---

## 11. The daily sequence that worked

```
ssh castline
bash /opt/commercials/bin/setup-broadcast.sh mike status          # token check
curl -X POST "http://api.castline.tv/api/day/reset?angler=mike"
bash /opt/commercials/bin/setup-broadcast.sh mike create --title "..." --description "..."
# angler starts Moblin
systemctl start tower@mike
bash /opt/commercials/bin/setup-broadcast.sh mike status          # expect live + OK
```

**Create the broadcast before starting the tower.** A tower restart is
survivable — tested to a full minute of no video with the broadcast staying live.

### Pre-flight, the day before — non-negotiable

Have each angler go live for 30 seconds while watching `bytesReceived` climb on
their path. **"I installed it" is not verification.** That check would have saved
day 1.
