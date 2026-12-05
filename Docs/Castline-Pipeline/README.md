# Castline streaming pipeline docs

These describe the live streaming side of Castline — the droplet, MediaMTX, the
FFmpeg transcode tower, commercials, the replay server and YouTube OAuth. That
system runs on the droplet, not in this repo's codebase. Moved here from the
claude.ai Project in December 2026.

**Start with `System-Primer.md`.** It describes the system as it is now and wins
over every other doc here. When it conflicts with the live server, the server wins.

| Doc | What it covers | Status |
|---|---|---|
| `System-Primer.md` | Droplets, DNS, MediaMTX, tower, systemd, commercials, replay, OAuth, Moblin, daily ops | Current (Oct 15, 2026) |
| `Architecture-Direction.md` | Where the platform is heading: control layer, multi-droplet, provisioning, at-will streaming, the Moblin fork question | Direction, mostly unbuilt |
| `OAuth-Approval-Checklist.md` | Steps to Google production OAuth approval, plus security items before anglers connect | Current; update statuses |
| `Commercial-Audio-Drift-Fix-2026-10-12.md` | How the commercial pipeline works now, the drift fix, adding a commercial, sizing | Current |
| `Angler-OAuth-Onboarding-Runbook.md` | Device-flow onboarding by phone, step by step, with troubleshooting | Current (automated by `onboard-angler.sh`) |
| `Technical-Learnings.md` | Short list of hard-won findings and gotchas | Current |
| `Tournament-Week-2026-09-19.md` | The NPFL Lake Dardanelle event: what happened, measurements, corrections | History |
| `Platform-Reference-v11-2026-07-14.md` | Moblin settings, deep links, remote control, why the tower transcodes, ruled-out approaches | History, condensed |

Older session references (July–September 2026) are still in the claude.ai Project
and weren't moved: the primer supersedes them.

Never put stream keys, OAuth client secrets, refresh tokens or server passwords
in this folder.
