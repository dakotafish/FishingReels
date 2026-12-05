# Tournament Streaming Platform — Master Reference v11 (condensed)

*Originally July 14, 2026. History document, condensed to the parts still useful.
Server addresses, the July on-water plan and the browser-viewer (`stream.html`)
constants are omitted as obsolete. Where this conflicts with `System-Primer.md`,
the primer wins.*

---

## 1. Moblin settings — canonical (from a live profile export, July 14)

| Setting | Value | Note |
| --- | --- | --- |
| SRT latency | 4000 ms | Deliberately reduced from 10000; excessive buffering introduces its own instability. Don't raise it back. |
| Overhead bandwidth | 25% | |
| Max bandwidth follows input | On | |
| B-frames | Off | |
| Connection priorities | Enabled, both at 10 (equal) | |
| Adaptive bitrate algorithm | Belabox | |
| Belabox minimum bitrate | 500 Kbps | |
| SRT implementation | Official (libSRT) | |
| Codec | H.265 / HEVC | Correct for a constrained uplink |
| Resolution / fps | 1280x720 / 30 | |
| Bitrate | 2 Mbps | |
| Rate control | ABR | |
| Adaptive resolution | On | Tower normalizes the canvas |
| Adaptive encoder resolution | On | |
| Keyframe interval | 2 s | |
| Audio | AAC, 128 kbps | |
| Background streaming | On, with PiP | |
| Stream profiles | Single: "Tournament Low" | |
| RealtimeIRL | On | |
| Web browser home | catch.html | |

---

## 2. `.moblinsettings` delivery

- ZIP archive containing `settings.json`, ~19 KB.
- Import is a **full settings replacement**, with a warning prompt — not a merge.
- Angler taps: Download → Files → tap → Open in Moblin → confirm warning.
- Per-angler fields: `streams[0].url` (the streamid), `streams[0].realtimeIrlPushKey`,
  `webBrowser.home`.
- A QR code of the per-angler download URL, scanned with the iOS Camera app, is
  the simplest hand-off.
- Plain HTTP worked in July; by September iOS blocked it behind an "unsecured
  website" prompt. Serve over HTTPS.

---

## 3. Moblin deep links — `moblin://`

Format: `moblin://?<URL-encoded JSON>`, schema defined by `MoblinSettingsUrl` in
`MoblinSettingsUrl.swift`.

**A `.moblinsettings` import wipes the phone's config. A deep link is
non-destructive** — it appends a stream and selects it. It's the only mechanism
safe to re-run on an already-configured phone.

| Object | Fields |
| --- | --- |
| stream (required) | name, url |
| stream (optional) | selected, backgroundStreaming, backgroundStreamingPiP, video, audio, srt, obs, twitch, kick |
| video | resolution, fps, bitrate, codec, bFrames, maxKeyFrameInterval |
| audio | bitrate |
| srt | latency, adaptiveBitrateEnabled, dnsLookupStrategy — that is all |
| webBrowser | home |
| remoteControl | password, assistant{enabled, port, relay{enabled, baseUrl, bridgeId}}, streamer{enabled, url} |

**Cannot carry:** RealtimeIRL, scene widgets, SRT tuning beyond latency
(overhead bandwidth, connection priorities, Belabox settings), rate control,
H.264 profile, adaptive encoder resolution. The in-app deep link creator exposes
less than the parser accepts (it omits `remoteControl`).

| Mechanism | Use for | Trade-off |
| --- | --- | --- |
| `.moblinsettings` + QR | First-time onboarding | Complete config; destructive; 5 taps |
| `moblin://` deep link | Re-asserting stream config safely | Non-destructive; 1 tap; no RealtimeIRL |
| Manual | RealtimeIRL push key | Two text fields |

---

## 4. Remote Control Assistant — operator monitoring

Confirmed working over the public internet (July 14). Gives the operator live
stream state, bitrate, connection status and thermal state from an angler's
phone, plus remote bitrate/scene/mic/zoom changes and logs.

- Both sides dial **outbound** over WebSocket to Moblin's hosted relay, paired by
  a bridge ID. No port forwarding.
- Assistant: Settings → Remote control → Assistant. Streamer: Settings → Remote
  control → Streamer, paste the assistant URL, same password.
- **Use the relay (`wss://`) URL, not the LAN (`ws://`) one.** The LAN URL fails
  silently across networks.
- The assistant view is reached via the Remote quick button, not Settings.
- On a weak link the connection drops and reconnects on its own.
- **Turn the preview off** (`previewFps` defaults to 1) — it competes with the
  stream for uplink.
- `remoteControl.password` is stored in plaintext in the settings export and is a
  shared secret across every angler who gets the template. Rotate it before
  distributing a template.
- Open: whether one assistant can monitor several streamers.

---

## 5. The golden template

Build the template by configuring a phone through Moblin's own UI and
re-exporting. **Don't hand-edit the JSON** — a malformed file fails at the dock.
Before distributing: rotate the remote-control password, decide widget state,
fix dangling LUT references, and strip personal config (API keys, Tesla block,
etc.).

---

## 6. Why the tower transcodes

**Copy mode and mid-stream commercial injection are mutually exclusive.**
YouTube receives one HEVC sequence header at broadcast start and doesn't
renegotiate; no FFmpeg flag fixes this. Transcoding continuously means every frame
comes from the platform's own encoder, so parameters never change.

- **H.265 on the boat**: the cellular uplink is bandwidth-constrained.
- **H.264 on the tower**: CPU-constrained, bandwidth free; libx265 costs ~3–4×
  the CPU for no benefit, since YouTube re-encodes everything anyway.
- **Output bitrate must exceed input** (~4–6 Mbps vs the phone's 2 Mbps), or the
  re-encode stacks a second generation of compression at the same starve level.
- Encode cost scales with the **output** canvas; keeping it at 720p is where the
  savings are. Running out of CPU in real time means the stream breaks, not that
  it slows down.

---

## 7. Debugging lessons

- **FFmpeg never sees a bonded stream.** srtla_rec reassembles; downstream is an
  ordinary SRT stream of MPEG-TS.
- **srtla_rec is a dumb pipe.** Start the SRT listener first, then srtla_rec. "Failed
  to confirm that a SRT server is reachable" at startup means nothing is listening yet.
- "failed to read the SRT sock, terminating the group" means **the listener died** —
  look there.
- **Docker caused the original failures:** container `127.0.0.1` is not the host's;
  SRT is UDP and needs explicit `/udp` port publishing. srtla_rec is built natively
  at `/opt/srtla/`.
- **FFmpeg exits when SRT drops.** `-listen 1` is RTMP-only. Recovery comes from a
  supervisor (systemd `Restart=always`).

---

## 8. Ruled out

- **NGINX-RTMP**: unmaintained, no Enhanced RTMP / HEVC.
- **Headless Chrome + Xvfb capture** for overlays: ~4 GB RAM per boat; obsolete.
- **Copy-mode anchor with parameter-matched commercials**: a byte-level contract
  with phone hardware encoders the platform doesn't control; breaks on any iOS or
  Moblin update.
- **Re-importing `.moblinsettings` on every launch**: destructive prompt every time,
  and it wipes deliberate on-water adjustments.
- False claims: `-flags +global_header` doesn't let a copy anchor renegotiate;
  `hevc_mp4toannexb` doesn't force new sequence headers; splitting socket-holder from
  worker doesn't fix the discontinuity at YouTube.

---

## 9. Open business questions (for Dave)

- YouTube's policy on burned-in third-party ad insertion on monetized channels.
- Ad category exclusivity (an angler's rod sponsor vs a network rod advertiser).
- Whether any live-interactive feature is planned (would change latency assumptions).
- Retention: VODs live on anglers' channels and leave with them; clips and ad
  proof-of-delivery must be kept independently.

**Strategic:** the streams live on anglers' channels and the overlay tech is
replaceable. The defensible assets are the clip archive, aggregate cross-angler
analytics, and sponsor proof-of-delivery reporting.

---

## 10. Operational reminders

- RealtimeIRL settings reset often; verify before every event (speed `-1` means it stopped).
- New YouTube channels need ~24 hours before they can go live.
- A dead lav mic battery doesn't break the stream — it sends near-silence. Check
  audio is live, not just connected.
- Starlink dish: elevated and stably mounted, not on a seat.
- Shade the phone; overheating causes dropouts.
