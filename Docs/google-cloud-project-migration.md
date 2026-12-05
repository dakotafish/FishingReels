# Moving Google sign-in and YouTube to the Castline Google Cloud project

A one-time runbook for moving the OAuth setup from a **personal** Google Cloud project to the **Castline** one. Do it before going public: Google's verification of the YouTube scope needs a privacy policy and terms on, and verified ownership of, castline.com. That ownership should sit with the Castline account, not a personal one.

## What changes and what doesn't

An OAuth client can't be moved between projects, so you **create a new client** in the Castline project and point the app at it. Only two values in `.env` change.

| `.env` variable | Change? | Notes |
|---|---|---|
| `GOOGLE_CLIENT_ID` | **Yes** | The new client's ID. |
| `GOOGLE_CLIENT_SECRET` | **Yes** | The new client's secret. |
| `PUBLIC_BASE_URL` | No | Same origin; the redirect URIs are re-registered on the new client instead. |
| `SESSION_SECRET_KEY` | No | Sessions don't depend on Google, so everyone stays signed in. |
| `TOKEN_ENCRYPTION_KEY` | No | Stored YouTube tokens get wiped anyway (see step 4). |
| everything else | No | |

Effect on existing data:
- **Users carry over untouched.** A Google account's `sub` (what `User.google_sub` stores) is the same no matter which project's client signs them in, so everyone matches their existing user and angler profile.
- **YouTube connections do not carry over.** A refresh token only works with the client that issued it. After the switch, every connected user has to connect YouTube again (step 4).

## 1. Create the project (Castline account)

1. Go to https://console.cloud.google.com and sign in as the **Castline** Google account. Check the account avatar at the top right.
2. Open the **project picker** (top left) → **New project**. Name it, e.g. `castline`. If Castline has a Google Workspace organization, pick it as the **Organization**. Click **Create**, then select the new project in the picker.

## 2. Recreate the setup in the new project

These are the same steps as `Docs/dev-guide.md` (*Google sign-in* and *Connecting YouTube*), all in the new project.

1. **Enable the API:** search for **YouTube Data API v3** → **Enable**.
2. **Configure the consent screen:** open **Google Auth Platform**, or **APIs & Services → OAuth consent screen** in older consoles.
   - **Branding:** set the app name to **Castline**, a user support email (a Castline address), and a developer contact email. The logo, home page, privacy policy and terms URLs can wait until you apply for verification.
   - **Audience:** set the user type to **External**. Don't choose **Internal**, even if it's offered: Internal limits sign-in to Castline Workspace accounts, and anglers use their own Google accounts. Leave the **Publishing status** on **Testing**, and add each developer's Google account under **Test users**.
   - **Data Access:** add the scopes `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile` and `https://www.googleapis.com/auth/youtube.force-ssl`.
3. **Create the OAuth client:** **Credentials** (or **Google Auth Platform → Clients**) → **Create credentials → OAuth client ID** → **Web application**. Name it, e.g. `castline-web`. Under **Authorized redirect URIs**, add both callbacks for every origin you use:
   ```
   http://localhost:5173/api/auth/google/callback
   http://localhost:5173/api/integrations/youtube/callback
   https://<prod-host>/api/auth/google/callback
   https://<prod-host>/api/integrations/youtube/callback
   ```
   Click **Create**, then copy the **Client ID** and **Client secret**. The secret is only fully shown once; you can download it as JSON from the same dialog.
4. **Add teammates as project members, if they need console access:** **IAM & Admin → IAM → Grant access**. Use the **Owner** or **Editor** role. Being a test user does not give console access.

## 3. Point the app at the new client

1. In **your** `FishingReels/.env`, replace these two lines:
   ```
   GOOGLE_CLIENT_ID=<new client ID>.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=<new client secret>
   ```
   Check you copied the right values: the number before the first `-` in the client ID must match the **Project number** on the Castline project's **Cloud overview → Dashboard**.
2. Restart the backend so it reads the new values:
   ```bash
   cd FishingReels && docker compose up -d backend
   ```
3. Every developer does the same in their own `.env`. Share the secret through a password manager, never through chat or git. `.env.example` keeps its placeholders and needs no change.
4. For prod, set the same two values wherever the prod `.env` lives, then restart its backend.

## 4. Reset YouTube connections

Connections made through the old client stay *active* in the database, but their refresh tokens are now rejected. Settings would keep showing "connected" while **Check again** fails. The cleanest fix is for each connected user to disconnect **before** you switch the credentials (Settings → **Disconnect**), which also revokes the old grant at Google.

If you've already switched, reset all links at once instead. **This is dev only:** in prod, plan the cut-over and tell users to reconnect.

```bash
cd FishingReels && make shell-db
```
```sql
UPDATE google_account_link
   SET status = 'revoked',
       access_token_encrypted = NULL,
       refresh_token_encrypted = NULL,
       access_token_expires_at = NULL;
UPDATE youtube_channel SET active = false;
```

Settings then shows **Reconnect** for those users. The old grant still appears in each user's Google account permissions until they remove it (step 6).

## 5. Verify

1. Open http://localhost:5173 and **sign in**. The consent screen should now show the **Castline** app name. You should land on your existing profile, not a new one.
2. Go to **Settings → Connect YouTube**, approve, and expect *YouTube connected.*
3. If you see `redirect_uri_mismatch`, a URI from step 2.3 is missing or mistyped. "Access blocked" means the account isn't a test user (step 2.2).

## 6. Clean up the personal project

Once everything works:
1. **Each tester:** at https://myaccount.google.com/permissions, remove the old app (the personal project's app name), so the stale grant goes away.
2. **In the personal account's console:** delete the old OAuth client (**Credentials** → trash icon), or shut down the whole project (**IAM & Admin → Settings → Shut down**). Deleting the client immediately invalidates anything still using it, so do this only after step 5.

## Afterwards: going public

Verification for the sensitive `youtube.force-ssl` scope happens in **this** project. The checklist (privacy policy, terms, verifying castline.com, scope justification, demo video) is under *Before real users can connect* in `Docs/dev-guide.md`. Domain ownership is proven in Google Search Console, signed in as the Castline account.
