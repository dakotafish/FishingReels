# Castline Commercial Audio Drift Fix — Project Write-up

Oct 12, 2026 · Dylan Scott

## Summary

Narrated commercials now stay in sync: every spot in the reel lands within about 5 ms of its video, steady over hours of looping. Before the fix, the voice ran 26 to 45 ms behind the picture and got worse with each spot in the reel.

The cause was the reel builder joining spots with their compressed (AAC) audio copied as-is. AAC stores sound only in whole 1,024-sample chunks, so each 15 s spot's audio came out 896 samples (18.7 ms) longer than its video, and each spot's encoder lead-in went untrimmed. The fix decodes each spot's audio on its own, pads it to exactly 720,000 samples, and stores the reel's audio uncompressed (PCM) beside the unchanged video.

Along the way, breaks moved to every 705 s (11.75 min), spots with sound are leveled to -24 LUFS when conformed, and the tower now refuses to start with a reel that doesn't match its records.

## For Dave

Each ad's sound was a hair longer than its picture, and those tiny errors added up as ads played back to back, so voices drifted out of sync. Now the system trims and pads every ad's sound to match its picture exactly before building the commercial reel, and checks it's exact every time. Ads with a voiceover, like Progressive, are back in rotation, turned down so they don't blast over the quiet fishing audio. Breaks now come about every 12 minutes.

## What changed

Eleven commits in `/opt/commercials/bin/` (the git repo on the droplet), newest first. The repo was started for this work; `62cf08e` is the untouched baseline.

| Commit | Script | Change |
| --- | --- | --- |
| latest | conform-spot.sh | Spots with real audio leveled to -24 LUFS with one fixed gain, true peak capped at -2 dBTP; silent spots untouched |
| c6036d0 | tower.sh | Local copy written as fragmented MOV, so it stays readable if a tower is killed |
| 282c6f2 | tower.sh | Off-by-default `TEE_OUT`: saves a local copy of the broadcast for measurement |
| f2799d4 | tower.sh, build-reel.sh | Schedule: a 30 s break every 705 s (47 slots, prime), replacing the 615 s test values |
| 4bb7385 | tower.sh | Loop sizes read from the reel's JSON; tower refuses to start on a missing, outdated or mismatched reel |
| 5e185ea | build-reel.sh | Reel audio sample count asserted (reel deleted on mismatch); `audio_samples` recorded in reel JSON |
| 3dd0fcf | build-reel.sh | The fix: each spot's audio decoded, padded to an exact count, muxed as PCM with stream-copied video |
| 38e92d9 | tower.sh | Off-by-default offline harness mode for measuring the real filter graph |
| cc10544 | tower.sh | Environment overrides for env folder, reel, schedule and loop sizes; defaults unchanged |
| ce655a8 | build-reel.sh | Environment overrides for conformed, manifest and reel folders; defaults unchanged |
| 62cf08e | all | Baseline before the fix |

The note in `3dd0fcf` about a truncated second spot was later traced to break-edge switching, not a defect. Outside git: Dave's reel was rebuilt with Miller Tech, Expos and Progressive; the previous reel, manifest and conformed spots are backed up in `reels/old/` and `conformed/old/`.

## How it works now

A sponsor file passes through three checked stages before it reaches a broadcast.

1. **Conform** (`conform-spot.sh`): rejects a spot that isn't 15 s (within 0.25 s) or 16:9, cuts it to exactly 450 frames at 1280x720, 30 fps, and levels audio to -24 LUFS if it has sound. Output goes to `conformed/`.
2. **Build the reel** (`build-reel.sh <angler>`): reads the angler's manifest, rechecks each spot is 450 frames, simulates a full day to prove every sponsor rotates into view, then joins the video as-is and the audio as exact PCM (720,000 samples per spot). It refuses to save a reel that is off by one frame or one sample, and writes the counts to `reels/<angler>.json`.
3. **Tower** (`tower.sh <angler>`): reads the loop sizes from that JSON, decodes the reel once at startup to confirm it matches, and refuses to start if not. It then loops the reel in a picture-in-picture panel during breaks.

**Schedule:** a 30 s break every 705 s (11.75 min), about 45 breaks in a 9-hour day. 705 / 15 = 47 slots, a prime, so any reel of 1 to 46 spots rotates fully. `tower.sh` and `build-reel.sh` each hold this value and must change together.

**Off by default, for testing:** `HARNESS_OUT` runs the real graph offline from a synthetic input; `TEE_OUT` saves a local copy of a live broadcast. Neither changes the production command when unset.

## Verification

Every test passed the plan's bar of under one video frame (33.3 ms). Sync was measured with test spots that put a white flash and a 20 ms beep on the same instant, then timing the beep against the flash in the output.

| Test | Result |
| --- | --- |
| Old AAC reel, offline harness (baseline) | Spot 1 +26.3 ms, spot 2 +45.0 ms (fails) |
| New PCM reels, 1, 2, 3 and 5 spots, offline harness | Every position +5.00 ms |
| 1-hour harness run, 120 loops of a 2-spot reel | 240 of 240 beeps at +5.00 ms, no change |
| Real tower on a dedicated 4-core box, slate input | +4.93 to +5.33 ms, speed 1.02x |
| Real tower, phone input, Dave's reel | Speed 1.01x; Progressive heard in sync |
| Loudness leveling | Progressive -13.9 to -23.8 LUFS; silent spots unchanged |

The steady +5 ms is most likely the output limiter's 5 ms look-ahead, which delays all audio equally. At break edges, the first or last ~20 ms of commercial audio can be cut, because the on/off switch acts on whole audio chunks; that was true before the fix and is finer than the video's own 33 ms switching. CPU with the new reel was within about 3% of the old one, inside the noise of a shared box, and memory was identical.

## Runbook

**Adding a commercial** (all on the build box, between broadcasts):

1. Copy the sponsor's file into `/opt/commercials/incoming/`.
2. Conform it: `/opt/commercials/bin/conform-spot.sh /opt/commercials/incoming/<file> /opt/commercials/conformed/<name>.mp4`. A wrong length or shape is rejected with a plain reason; ask the sponsor for a 15 s, 16:9 version.
3. Back up the current reel: copy `reels/<angler>.mp4` and `.json` into `reels/old/` with a date.
4. Add the spot to `/opt/commercials/manifests/<angler>.json` (file, sponsor, date added, audio).
5. Rebuild: `/opt/commercials/bin/build-reel.sh <angler>`. It must end with `REEL BUILT` and exit 0.
6. Restart the tower so it loads the new reel: `systemctl restart tower@<angler>`.

**Gotchas**

- Never rebuild a reel while its tower is broadcasting; the rebuild overwrites the file the tower reads.
- 30-second spots are rejected today. Supporting them needs reel-builder changes, and a 30 s break would usually cut them in half.
- Commit script changes with git before snapshotting: `git -C /opt/commercials/bin status`, then `add` and `commit`.

**Real-time test routine** (the build box can't run a tower at 1.0x):

1. Commit everything, then snapshot the build box in the DigitalOcean panel.
2. Create a CPU-Optimized droplet from that snapshot, same region (4 vCPU / 8 GB is the smallest offered there).
3. Log in with `ssh root@<new IP>`; the hostname still reads `Castline-build`, so check the IP.
4. Run read-only checks, then the test. Never run the same angler's tower on two boxes at once.
5. Destroy the droplet (powered off still bills) and delete the snapshot if it's no longer needed.

Measurement tools live in `/opt/commercials/synctest/`: the marker reels and `measure.py`. Run `measure.py` without the optional priming argument on tower local copies.

## Sizing

One tower needs about 1.25 dedicated cores with live camera video, so a 4-core box runs 2 towers comfortably. CPU is the limit, not memory, and towers belong on dedicated-CPU droplets: steal on the shared build box reached 20%.

| Measure | Value | Basis |
| --- | --- | --- |
| Build box (1 shared vCPU), one tower | 0.56x to 0.69x real time | Measured; can't run towers |
| One tower, slate input | about 1.0 core | Measured, dedicated box |
| One tower, live camera | about 1.25 cores; plan 1.25 to 1.5 | Measured, 10 min, one phone |
| 4 vCPU / 8 GB box | 2 towers at about 70% CPU | Calculated |
| 8 vCPU box | about 4 towers | Estimate |
| Memory per tower | about 300 MB plus 155 MB per reel spot | Estimate |

These rest on one short run with one phone. Before planning an event, run 3 to 4 towers together on a dedicated box for half an hour.

## Pinned for later

- [ ] Tower recovery: if a tower's live input ends, it keeps broadcasting a frozen, silent picture. Fix is `-shortest` so it exits and systemd restarts it. First check whether `setup-broadcast.sh` enables YouTube auto-stop, which could end a broadcast on restart.
- [ ] Optional growing restart delay in `tower@.service`, so a long MediaMTX outage doesn't exhaust the 10-restarts-in-2-minutes limit. Keep a copy of the unit in the repo.
- [ ] Commercial volume setting in `tower.sh`, tuned against real fishing audio. A desk test measured live audio at -35 LUFS against ads now at -24.
- [ ] Measure 3 to 4 towers together on a dedicated box.
- [ ] Decide whether to support 30-second spots.
- [ ] Review the output limiter's auto-level, which lifts all audio about 0.45 dB.
- [ ] Per-angler reels: `tower.sh` points every angler at Dave's reel today.
- [ ] Take a fresh golden snapshot of the build box; delete `synctest/` before any snapshot meant for tournaments.
