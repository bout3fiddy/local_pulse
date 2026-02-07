# Supabase Auth Setup (Production)

Use this checklist to enable Supabase Auth for the Local Pulse production deployment.

## 1) URL Configuration (required)
In Supabase Dashboard:
1. Go to **Authentication → URL Configuration**.
2. Set **Site URL** to your production domain:
   - `https://localpulse.nl`
3. Add **Redirect URLs** for any destinations you use after login/sign-up:
   - `https://localpulse.nl/**`
   - `https://www.localpulse.nl/**`
   - Local dev (optional): `http://localhost:3000/**`

Why this matters:
- Supabase only redirects to allowed URLs.
- Email confirmations and password resets use the Site URL when no `redirectTo` is supplied.

## 2) Email/Password Provider (required if using email login)
In Supabase Dashboard:
1. Go to **Authentication → Providers**.
2. Enable **Email** provider.
3. Choose whether to require **email confirmation** before sign-in (recommended for prod).

If you use passwordless/magic-link, make sure your redirect URLs are allowlisted (Step 1).

## 3) SMTP (required for real users)
Supabase’s built-in SMTP only sends to team members. For production, configure custom SMTP so real users can receive confirmation/reset emails.

In Supabase Dashboard:
1. Go to **Authentication → SMTP**.
2. Add your SMTP provider credentials (SendGrid, Postmark, SES, etc.).

Without SMTP, Supabase will refuse to deliver emails to addresses outside your team.

## 4) OAuth Providers (optional)
If you want Google sign-in:
1. In Google Cloud Console, create an OAuth **Web application** client.
2. Add **Authorized JavaScript origins**:
   - `https://localpulse.nl`
   - `http://localhost:3000` (local dev only)
3. Add the **Authorized redirect URI** shown in Supabase → Auth → Providers → Google.
4. In Supabase, enable **Google** and paste the Client ID/Secret.

Repeat similar steps for other OAuth providers (GitHub, Apple, etc.).

## 5) Secrets in GCP (required for deployment)
Make sure these secrets exist in **GCP Secret Manager** (no values in Git):
- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SECRET_KEY`
- `SUPABASE_DATABASE_URL`

These are already referenced by the deploy scripts.

## 6) Verify
1. Trigger a sign-up or sign-in from the frontend.
2. Confirm:
   - The user appears in **Supabase → Authentication → Users**.
   - Redirect after login returns to your site (or `redirectTo` target).
   - Email confirmations/reset emails arrive (SMTP step required).

If redirects fail, re-check Step 1. Supabase will reject any redirect not on the allowlist.
