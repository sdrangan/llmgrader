---
title: Setting up Google OAuth
parent: Putting It Online
nav_order: 1
has_children: false
---

# Setting up Google OAuth

You sign in to your portal's admin pages with a Google account. For that, Google needs to know your portal, which you set up once, in Google's
console. It is free, and a normal Google account is enough.

Students don't need it: they can use the portal without signing in. What is stored when someone does is in the
[privacy notes](../../overview/dataprivacy.md). **You don't need it on your own laptop either:** see
[Running the Portal Locally](../deploy/local.md).

## Ask the agent

> Walk me through the Google sign-in setup for my portal, one step at a time.

This happens in Google's console, under your account, so the agent can't do it
for you. It gives you each step, works out the redirect URI from your
service's name, and helps when a screen doesn't match these instructions.

## Where it stops for you

1. **At every step**: you do it and say what you see.
2. **At the client ID and secret**: you copy them into Render yourself. Don't
   paste the secret into the conversation.

## 1. Choose the portal's name

Choose the name that your Render service will have, such as `my-portal`. Your portal's address is then `https://my-portal.onrender.com`, and Google asks for it below.

## 2. Create the credentials

1. Open the [Google Cloud Console](https://console.cloud.google.com/), and create a project, or select one that you have.
2. Open **APIs & Services → OAuth consent screen**. If Google asks, configure it. Any app name will do, such as *LLM Grader*.
3. Open **APIs & Services → Credentials**, and select **Create Credentials → OAuth client ID**.
4. Choose **Web application**.
5. Under **Authorized redirect URIs**, add your portal's address with `/auth/callback` at the end:

   ```text
   https://<name>.onrender.com/auth/callback
   ```

6. Save, and copy the **Client ID** and the **Client secret**.

## 3. Give them to Render

Render asks for these when you [create the service](../deploy/render.md#2-create-the-service-from-the-blueprint):

| Variable | Value |
|----------|---------|
| `LLMGRADER_GOOGLE_CLIENT_ID` | The client ID |
| `LLMGRADER_GOOGLE_CLIENT_SECRET` | The client secret |
| `LLMGRADER_GOOGLE_REDIRECT_URI` | The address from step 2, exactly the same |
| `LLMGRADER_INITIAL_ADMIN_EMAIL` | The email of the Google account that you will sign in with. It becomes the first admin |

A fifth, `LLMGRADER_SECRET_KEY`, keeps people signed in when the portal restarts. The Blueprint makes it for you.

## Troubleshooting

- **The Sign in button does not work:** check the client ID, the client secret and the redirect URI.
- **Google reports a redirect mismatch:** compare the address in the browser, the variable on Render and the redirect URI in Google's console, character
  by character.
- **You can sign in, but are not an admin:** your email has to be the one in `LLMGRADER_INITIAL_ADMIN_EMAIL`, or already in the admin list.
- **Everyone is signed out after a restart:** `LLMGRADER_SECRET_KEY` has to stay the same.

---

Next: [Deploying on Render](../deploy/render.md)
