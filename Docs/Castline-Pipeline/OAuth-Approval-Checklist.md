# Castline Google OAuth Approval Checklist

Oct 15, 2026 · Dylan Scott

## Where things stand

Statuses are based on what was done and verified through October 13, 2026, except rows whose notes say Dec 5, 2026, which were updated that day. Update the Status column as you go.

**Goal:** Google verification for an app where anglers connect their own YouTube channels so Castline can create and run live broadcasts. Request one scope, `https://www.googleapis.com/auth/youtube`, for broadcasting only. Viewership data is tabled.

**Target:** submit data access verification by mid-November, which leaves room for a round or two of Google's questions before the next event.

**Status key**

- **Done:** completed and checked.
- **Drafted:** a draft exists but needs input before it is final.
- **Decided:** settled, but nothing has been built or entered yet.
- **Open:** not started, or not confirmed.

**Order that matters:** the homepage, privacy policy and domain verification come first. Branding must be published before data access can be requested, and a passing brand check is only valid for 7 days, so don't run it until everything else is ready.

## Checklist

### 1. Server and HTTPS

| Step | Status | Notes |
| --- | --- | --- |
| HTTPS on api.castline.tv with a Let's Encrypt certificate | Done | Verified: 200 over HTTPS, renewal dry run passed |
| Page references switched from http:// to https:// | Done | Button test passed afterward |
| HLS test view proxied over HTTPS at /hls/ | Done | Video plays through the proxy |
| castline.tv and www served from their own folder with a Cloudflare Origin Certificate | Done | Folder is /var/www/castline-site; 200s reported |
| Cloudflare SSL/TLS mode set to Full (strict) | Done | Confirmed in the dashboard (SSL/TLS, Overview) on Dec 5, 2026 |

### 2. Public website

| Step | Status | Notes |
| --- | --- | --- |
| Homepage live, public, describing what Castline does | Open | Being built in this repo; needs the app name, description, privacy link and contact email |
| Privacy policy text written | Drafted | Brackets and [CONFIRM] items still need answers |
| Privacy policy published on castline.tv and linked from the homepage footer | Open | Must be the same domain as the homepage |
| Policy section 8 (token storage) made accurate | Open | Where tokens will be stored has not been inspected or built |
| One primary Castline logo chosen, as a square PNG | Open | Martha is working on it (as of Dec 5, 2026); it must read clearly on a white background |
| Operator named in the policy | Decided | Castline. Confirmed Dec 5, 2026: there is no registered business name |

### 3. Google Cloud project

| Step | Status | Notes |
| --- | --- | --- |
| Verify castline.tv in Search Console with a DNS TXT record | Done | Domain property verified Dec 5, 2026, with a TXT record added by hand in Cloudflare (no Cloudflare access granted to Google). Leave the record in place permanently |
| Scope chosen: youtube | Decided | Works with the web client; no narrower scope exists for these calls |
| Declare the scope on the Data Access page and check its classification | Open | Confirm whether the console says sensitive or restricted |
| Create a Web application OAuth client with an HTTPS redirect URI | Open | The current client is the TVs and Limited Input devices type |
| Save the new client secret on the server only | Open | Shown once at creation; never in website code or this repo |
| Branding page filled in: name, logo, castline.tv@gmail.com, homepage and policy links | Open | Check that the support email field accepts that address |
| Verify Branding, then publish within 7 days | Open | Do this last, once the pages are live |
| Delete the old device-flow client | Open | After the web client works |

### 4. The Connect YouTube feature

| Step | Status | Notes |
| --- | --- | --- |
| Connect YouTube button on the angler account page | Open | Plain text label; placeholder is fine for now. Dec 5, 2026: Dakota has a working prototype on an unpushed branch; the test account connected through Google's consent screens (unverified-app warning shown, as expected). Review once pushed |
| Server start and callback endpoints | Open | Redirect to Google, check the state value, exchange the code |
| Refresh token stored securely, with a Disconnect option | Open | Outside any web root, readable only by the service account |
| Not-enabled-for-live-streaming message | Open | Shown when the angler's channel can't stream yet |
| Test Google account with a live-streaming-enabled channel | Done | Live streaming enabled (Dec 5, 2026). Still add it as a test user in the Cloud project |

### 5. Submission

| Step | Status | Notes |
| --- | --- | --- |
| Scope justification text | Drafted | In the privacy policy draft doc |
| Demo video recorded and uploaded as Unlisted on YouTube | Open | Needs the working flow; must show the client ID in the address bar |
| Submit data access verification in the Verification Center | Open | Target: mid-November |
| Answer Google's follow-up questions | Open | Watch castline.tv@gmail.com |

## Security items before anglers connect

Server hardening items (firewall, access control, credential rotation) are tracked outside the repo.

## Notes

- If Moblin shows a stream as live but nothing publishes after an app update, fully quit and relaunch the app before debugging the server.
- Keep the homepage and privacy policy addresses stable after approval, because changing them counts as a branding change that needs re-verification.
- Adding Google sign-in later, using only the basic identity scopes, should not need a new review. Confirm against Google's policy pages before relying on that.
