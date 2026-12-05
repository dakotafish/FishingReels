# Castline — Technical Learnings

Hard-won findings from building the pipeline, collected across sessions through
October 2026. Short form; detail is in the other docs in this folder.

## Commercial insertion

- Commercial audio drift root cause (first layer): `aloop`'s `size` parameter is in samples, not frames.
- The `loop`/`aloop` in-graph filter approach eliminates visual drift and bleed frames.
- AAC frame-boundary rounding caused ~18 ms per spot of accumulated audio drift. Fixed Oct 2026 by storing reel audio as PCM padded to exact sample counts (see `Commercial-Audio-Drift-Fix-2026-10-12.md`).
- Dave wants a mix of silent and narrated commercials (decided 2026-09-28).
- Rotation rule: cycle ÷ 15 must be prime, so every spot in the reel gets shown.
- Production schedule: a 30 s break every 705 s (~12 min; 47 slots, prime). Replaced 345 s (23 slots) as too frequent.
- Common spot counts (3, 4, 6, 8, 12) silently show only two spots with a 360-second interval — the reason for the prime rule.

## MediaMTX and stream continuity

- `alwaysAvailable` cannot be placed on wildcard paths; it requires explicitly named per-angler paths created before anglers publish.
- `alwaysAvailableFile` and `alwaysAvailableTracks` are mutually exclusive.
- The slate file must match the live stream's exact track characteristics (codec, sample rate, channel count).
- `alwaysAvailable` makes a path always look readable, so `cutClip()`'s active-stream check must test whether a real publisher is connected, not just whether the path is readable.
- Dropout diagnostic pattern: publisher EOF + recorder drift-reset-then-resume pair = successful slate substitution; EOF with no recorder pair = tower died.
- Every drift reset starts a new recording file, so a catch logged shortly after a dropout may reach back past the start of the current file and silently produce a truncated or errored clip.
- A standby card should be a static PNG with `anullsrc` audio, not a looping MP4 — continuous MP4 decode spikes under correlated dropouts; a PNG costs one decode into RAM.
- MediaMTX API security: bind to `127.0.0.1:9997`; disable unneeded listeners (RTSP, WebRTC, MoQ, RTMP).
- The srtla systemd unit needs `After=network.target mediamtx.service` and `Requires=mediamtx.service` to prevent a startup race.

## Encoding architecture

- Always transcode: copy mode and mid-stream commercial injection are mutually exclusive. YouTube receives one sequence header at broadcast start and doesn't renegotiate.
- The tower outputs libx264 (CPU-constrained, bandwidth free in the datacenter); Moblin sends H.265 (efficient on a constrained cellular uplink). Different binding constraints, not in conflict.
- Filter graph CPU split: encoder ~42% of tower CPU, filter graph ~58%. GPU offload of the encoder alone captures less than half the available win.

## Overlays

- `drawtext` `reload` re-reads the text file inside the filter graph with no demuxer teardown, giving gapless updates.
- `reload=60` (2 seconds at 30 fps) balances efficiency and update latency; all counter instances use it for consistency.
- `DISPLAY_DELAY_MS=0` for burned-in overlays: pages used as Moblin browser sources burn into the captured video rather than playing back via HLS, so no playback-delay compensation is needed.
- FFmpeg composites media, not HTML. Build server-side graphics (e.g. a future leaderboard) as PNGs, not HTML overlays.

## YouTube API

- `liveBroadcasts.update` costs 1 unit (not 50); per-angler cost is ~2 units. Quota is not a constraint at any realistic Castline scale.
- `liveStreams.update` is dangerous: it creates a custom stream key that YouTube Studio silently switches to, causing an outage. Avoid entirely.
- `liveBroadcasts.list`: query `active` and `upcoming` as separate calls with small `maxResults`; `upcoming` catches broadcasts in `ready` state.

## Operational gotchas

- Node.js 18 resolves `localhost` to IPv6 `::1` first — use `127.0.0.1:9997` explicitly in `server.js` for MediaMTX API calls.
- `/day/reset` is a POST route; always `curl -s -X POST`. Omitting `-X POST` silently returns 404.
- Morning reset order: POST reset first, then reload the phone page.
- iOS Auto-Lock must be Never for tournament streaming — locking cuts the Moblin stream regardless of PiP background mode.
- `.moblinsettings` is a ZIP containing `settings.json`; import is a full destructive replacement.
- Per-angler `.moblinsettings` fields: `realtimeIrlPushKey`, the SRT stream URL `streamid`, and `webBrowser.home`.
- A wipe template must explicitly blank sensitive fields — one derived from the golden template without clearing them reasserts rather than clears them.
- Linux filenames are case-sensitive: a 404 with a healthy nginx means the file isn't where you think it is. Run `ls -la` before debugging anything else.
