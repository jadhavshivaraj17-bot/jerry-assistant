# Connect posting accounts

Jerry posts only through the official YouTube, Instagram, and LinkedIn APIs. Nothing is posted until that account is connected. Client ids and client secrets stay in Settings or in the environment. Do not commit them.

## Where to paste the ids

Open Settings, then Connect accounts. The three client id fields start empty. Paste the public client id for each service. If the provider requires a client secret for the token exchange, paste it in the matching secret field on that screen, or set `GOOGLE_CLIENT_SECRET`, `META_CLIENT_SECRET`, or `LINKEDIN_CLIENT_SECRET` on the relay. Tokens are stored in the device keystore, or with DPAPI on Windows through the same secure storage.

Desktop sign-in returns to `http://127.0.0.1:8765/oauth`. Android sign-in returns to `app.jerry.jerry://oauth`.

## Google Cloud, for YouTube

1. Create a project in Google Cloud.
2. Enable YouTube Data API v3.
3. Configure the OAuth consent screen. While the app is in Testing, refresh tokens expire after 7 days. Publish the app to production so the refresh token does not expire on that 7-day limit. Google may still ask you to verify the app before other people can connect.
4. Create an OAuth client. Use a Desktop client for the Windows app, and an Android or custom-scheme client for the phone.
5. Add the redirect URIs above.
6. Use the scope `https://www.googleapis.com/auth/youtube.upload`.
7. Paste the client id in Connect accounts, then choose Sign in for YouTube.

Uploads use the YouTube resumable upload endpoint.

## Meta, for Instagram

1. Create a Meta developer app.
2. Add Instagram and Facebook Login.
3. The Instagram account must be a Business or Creator account linked to a Facebook Page.
4. Request `instagram_basic`, `instagram_content_publish`, and `pages_show_list`.
5. Add the same redirect URIs.
6. Paste the app id in Connect accounts, then choose Sign in for Instagram.

Instagram Reels publishing needs a public HTTPS URL for the video. A file that exists only on the phone or laptop cannot be fetched by Meta. Jerry creates a Reels container, then publishes that container, then deletes the public copy.

The default host is S3-compatible storage, such as Cloudflare R2 or the Supabase Storage free tier. Set these on the relay, or in the relay environment:

- `S3_ENDPOINT`
- `S3_BUCKET`
- `S3_ACCESS_KEY`
- `S3_SECRET_KEY`
- `S3_REGION` (optional, default `auto`)

Jerry uploads the MP4, gives Instagram a signed URL that expires in 15 minutes, and deletes the object after publish.

If those storage settings are missing, Jerry falls back to a Cloudflare quick tunnel. `cloudflared` must be installed on the relay. The tunnel exposes `/media/<one-time-token>` on the relay. That path works once for the publish window and expires afterward. The tunnel URL is temporary and is not a permanent public site.

## LinkedIn

1. Create a LinkedIn developer app.
2. Add Sign In with LinkedIn using OpenID Connect, and Share on LinkedIn.
3. Use `openid`, `profile`, and `w_member_social` for a personal post.
4. Add `w_organization_social` only after LinkedIn approves the app for organization posting.
5. Add the same redirect URIs.
6. Paste the client id in Connect accounts, then choose Sign in for LinkedIn.

LinkedIn video posting initializes an upload, sends the file, finalizes the upload, then creates the post.

## What Jerry will not do

Jerry does not post through a browser session, and it does not scrape these sites. A disconnected account stays at `not posted: account not connected`. `Jerry, stop posting` stops the queue.
