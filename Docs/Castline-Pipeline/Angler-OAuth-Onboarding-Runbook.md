# Angler OAuth Onboarding Runbook

**Purpose:** Get an angler's YouTube refresh token and stream key remotely, over the phone, without being in the same room.

**Drafted:** 2026-09-10, from the tested manual run. Since then `onboard-angler.sh` automates Parts B and C (see `System-Primer.md` §10). This runbook remains the reference for what the script does and for troubleshooting.

**Method:** Google's OAuth device flow (the "TVs and Limited Input devices" client type). The angler approves on their own phone by entering a short code at google.com/device. No laptop needed on their end.

---

## Timing rules

- **Refresh tokens expire after 7 days** while the app is in Testing mode. Mint tokens no more than a few days before an event.
- **Live access takes 24 hours.** The angler must request live streaming on their channel at least a day before they can stream at all. This is the only step with a delay you cannot control. Chase this first.
- **A stream key doesn't exist until the angler opens YouTube Studio → Go Live → Stream tab.** Have them do it before the call.
- The device code from Step B2 expires (check `expires_in`, typically 30 minutes). Don't generate it until the angler is actually on the phone.
- Running consent again for the same angler replaces their previous token. Do it once.

---

## Part A — Before the call

1. **Angler requests live access** on their YouTube channel. Confirm they've done it and that 24 hours have passed.

2. **Add their Google account as a test user.** Google Cloud console, project **CastLine Test**, Google Auth Platform > Audience > Test users.
   - Use the Google account that **owns the YouTube channel**. If they use a Brand Account, it's the personal Google account that manages it, not the channel name.
   - The list caps at 100 and removing someone does not free their slot. Enter it correctly the first time.

3. **Confirm your own account is still on that list** if you plan to test anything alongside.

4. **Warn them what they'll see**, so nothing surprises them mid-call:
   - An "unverified app" warning. They tap **Advanced**, then continue.
   - A request for full management of their YouTube account. There is no narrower permission that covers broadcasts.
   - If they have a Brand Account, they'll be asked which channel to authorize. Picking the wrong one produces a working token for the wrong channel.

5. **Have them near a phone with their Google account signed in**, and allow 10 minutes.

---

## Part B — On the call

All commands run on the droplet: `ssh castline`

Replace `ANGLER` with the angler's name throughout.

### B1. Load credentials

```
source /root/.castline-oauth
echo ${#CID} ${#CSEC}
```

Both numbers should be non-zero. If either is 0, the secrets file didn't load.

### B2. Request the device code

```
curl -s -d "client_id=$CID&scope=https://www.googleapis.com/auth/youtube" https://oauth2.googleapis.com/device/code > /root/device-code.json
chmod 600 /root/device-code.json
```

Display the parts that are safe to read aloud:

```
python3 -c "import json;d=json.load(open('/root/device-code.json'));print('URL: ',d['verification_url']);print('Code:',d['user_code']);print('Valid',d['expires_in'],'sec / poll every',d['interval'],'sec')"
```

Capture the device code without printing it:

```
export DCODE=$(python3 -c "import json;print(json.load(open('/root/device-code.json'))['device_code'])")
```

### B3. Read it to the angler

> "On your phone, open a browser and go to **google.com/device**. Sign in with the Google account that owns your YouTube channel if it asks. Then enter this code: **[read the user_code]** — it's case-sensitive, so match the capital letters exactly."

Then:

> "You'll see a warning that the app isn't verified. That's expected — tap **Advanced**, then continue. Next it'll ask to manage your YouTube account. That's what lets me set up your broadcasts. Tap **Allow**."

If they're asked to choose a channel, have them read the options aloud before picking.

**Wait for them to confirm they've finished before running B4.** Running it early returns `authorization_pending`.

### B4. Collect the token

```
curl -s -d "client_id=$CID&client_secret=$CSEC&device_code=$DCODE&grant_type=urn:ietf:params:oauth:grant-type:device_code" https://oauth2.googleapis.com/token > /root/.oauth-ANGLER.json
chmod 600 /root/.oauth-ANGLER.json
```

Check it without printing secrets:

```
python3 -c "import json;d=json.load(open('/root/.oauth-ANGLER.json'));print('refresh_token present' if 'refresh_token' in d else d)"
```

If this prints an error instead, see Troubleshooting below. Otherwise:

```
export ATOK=$(python3 -c "import json;print(json.load(open('/root/.oauth-ANGLER.json'))['access_token'])")
echo ${#ATOK}
```

Expect roughly 250 characters. **If it prints 0, stop** — the calls below will fail with a misleading "missing credential" error.

---

## Part C — Verify (do this while they're still on the phone)

### C1. Confirm the right channel

```
curl -s -H "Authorization: Bearer $ATOK" "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"
```

Check the channel **title** matches the angler. This is what catches a wrong-channel approval, and it's much easier to fix while they're still on the line.

Record the channel **ID** (starts with `UC`). It's needed if you use a channel-based profile page embed.

### C2. Get the stream key

```
curl -s -H "Authorization: Bearer $ATOK" "https://www.googleapis.com/youtube/v3/liveStreams?part=snippet,cdn&mine=true"
```

Under `ingestionInfo`:
- `ingestionAddress` — YouTube's RTMP endpoint
- `streamName` — **this is the stream key**

If several streams come back, match by title to find the persistent default. Cameras and hardware encoders create their own stream objects, so a channel may list several and no default.

Record the key for the tower config. Never paste it into a chat, a ticket, a commit, or a shared doc.

### C3. Release the angler

Once C1 shows the right channel and C2 returns a key, their part is done. Tell them what's next: a short test stream before the event where they run Moblin while you confirm video reaches their channel.

---

## Part D — Verify the refresh path (same day, after the call)

The daily script never has a fresh access token. It only has the refresh token and trades it for a new one each run. Prove that works before the event.

```
source /root/.castline-oauth
export RTOK=$(python3 -c "import json;print(json.load(open('/root/.oauth-ANGLER.json'))['refresh_token'])")
curl -s -d "client_id=$CID&client_secret=$CSEC&refresh_token=$RTOK&grant_type=refresh_token" https://oauth2.googleapis.com/token > /root/.access-ANGLER.json
chmod 600 /root/.access-ANGLER.json
python3 -c "import json;d=json.load(open('/root/.access-ANGLER.json'));print('ok, expires in',d['expires_in'],'sec') if 'access_token' in d else print(d)"
```

Expect about 3600 seconds. Then prove the new token actually works:

```
export ATOK=$(python3 -c "import json;print(json.load(open('/root/.access-ANGLER.json'))['access_token'])")
curl -s -H "Authorization: Bearer $ATOK" "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true"
```

The channel coming back means the refresh path is sound.

Note: the refresh response contains **no new refresh token**. The original keeps working until it expires.

---

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| `authorization_pending` | They haven't finished approving | Wait, re-run B4 |
| `slow_down` | Polled too fast | Wait several seconds, re-run B4 |
| `expired_token` / `invalid_grant` | Device code timed out | Start over at B2 with a fresh code, re-approve, reset `DCODE` |
| `invalid_client` | Wrong client ID/secret, or client isn't the TVs and Limited Input devices type | Check the console |
| `access_denied` | They tapped Deny | Start over at B2 |
| 403 "unregistered callers" or 401 "missing required authentication credential" | `$ATOK` is empty — no token was sent at all | Re-run the `export ATOK=` line, check `echo ${#ATOK}` |
| 401 "invalid credentials" | Access token aged out (they last ~1 hour) | Run Part D to mint a new one |
| Wrong channel name in C1 | They approved with the wrong account or Brand Account | Redo from B2 with the correct account; add it as a test user first if needed |
| Zero streams returned in C2 | No stream object exists yet | Have them open YouTube Studio → Go Live → Stream tab, then re-run C2 |

**If a session drops mid-flow**, shell variables are lost but files survive. Recover with:

```
source /root/.castline-oauth
export ATOK=$(python3 -c "import json;print(json.load(open('/root/.oauth-ANGLER.json'))['access_token'])")
```

`DCODE` can be recovered the same way from `/root/device-code.json` if the code hasn't expired.

---

## Mid-event recovery

If a token dies during an event, re-consent is a phone call and about two minutes of the angler's time. They can do it from a boat ramp. Run Part B again with a fresh code.

Pre-created broadcasts are the safety net: if they already exist with auto-start enabled, a dead token costs you title updates, not the broadcast itself.

---

## Files this creates, and snapshot hygiene

| File | Contents | Keep? |
|---|---|---|
| `/root/.castline-oauth` | Client ID and secret | Yes |
| `/root/device-code.json` | Throwaway device code | Delete after each run |
| `/root/.oauth-ANGLER.json` | Refresh token | Yes, until it expires |
| `/root/.access-ANGLER.json` | Short-lived access token | Disposable |

All should be `chmod 600`.

**Before taking a snapshot:** everything in `/root` gets baked into the image and into every droplet built from it. Decide deliberately what carries over, and clear angler token files from temporary droplets before teardown.
