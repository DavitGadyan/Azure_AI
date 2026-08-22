/**
 * Sign-in, both ways.
 *
 * In Azure this is MSAL: authorization code with PKCE against Entra ID, acquiring an
 * access token for the API's own scope. The backend then exchanges that token
 * on-behalf-of for Microsoft Graph, so every read happens in the user's own
 * permission context.
 *
 * In local mode there is no tenant, so the backend mints a development token for a
 * fixture user and this module holds it. The important property is that the request
 * path is identical: the same header, the same validation, the same principal. Local
 * mode does not skip authentication, it substitutes the issuer.
 */

import type { AccountInfo, PublicClientApplication } from "@azure/msal-browser";

const APP_ENV = process.env.NEXT_PUBLIC_APP_ENV ?? "local";
const CLIENT_ID = process.env.NEXT_PUBLIC_ENTRA_CLIENT_ID ?? "";
const TENANT_ID = process.env.NEXT_PUBLIC_ENTRA_TENANT_ID ?? "";
const API_SCOPE =
  process.env.NEXT_PUBLIC_API_SCOPE ?? "api://ilri-corporate-ai/access_as_user";
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export const isLocalMode = APP_ENV === "local";

const DEV_USER_KEY = "ilri-dev-user";
let devToken: string | null = null;
let devUserId: string | null = null;
let msal: PublicClientApplication | null = null;

/** Local mode: swap the signed-in fixture user, to demonstrate the permission model. */
export async function setDevUser(userId: string): Promise<void> {
  if (typeof window !== "undefined") window.localStorage.setItem(DEV_USER_KEY, userId);
  devUserId = userId;
  devToken = null;
  await getAccessToken();
}

export function getDevUserId(): string {
  if (devUserId) return devUserId;
  if (typeof window !== "undefined") {
    devUserId = window.localStorage.getItem(DEV_USER_KEY) ?? "u-amina";
  }
  return devUserId ?? "u-amina";
}

async function getDevToken(): Promise<string | null> {
  if (devToken) return devToken;
  try {
    const response = await fetch(`${API_BASE}/v1/dev/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: getDevUserId() }),
    });
    if (!response.ok) return null;
    const body = (await response.json()) as { access_token?: string };
    devToken = body.access_token ?? null;
    return devToken;
  } catch {
    // The backend is not running. The architecture page still renders — that is why
    // its data is static.
    return null;
  }
}

async function getMsal(): Promise<PublicClientApplication | null> {
  if (!CLIENT_ID || typeof window === "undefined") return null;
  if (msal) return msal;
  const { PublicClientApplication } = await import("@azure/msal-browser");
  msal = new PublicClientApplication({
    auth: {
      clientId: CLIENT_ID,
      authority: `https://login.microsoftonline.com/${TENANT_ID}`,
      redirectUri: window.location.origin,
    },
    cache: { cacheLocation: "sessionStorage", storeAuthStateInCookie: false },
  });
  await msal.initialize();
  return msal;
}

export async function signIn(): Promise<AccountInfo | null> {
  if (isLocalMode) {
    await getDevToken();
    return null;
  }
  const client = await getMsal();
  if (!client) return null;
  const result = await client.loginPopup({ scopes: [API_SCOPE] });
  return result.account;
}

export async function signOut(): Promise<void> {
  if (isLocalMode) {
    devToken = null;
    return;
  }
  const client = await getMsal();
  await client?.logoutPopup();
}

export async function getAccount(): Promise<AccountInfo | null> {
  if (isLocalMode) return null;
  const client = await getMsal();
  return client?.getAllAccounts()[0] ?? null;
}

export async function getAccessToken(): Promise<string | null> {
  if (isLocalMode) return getDevToken();

  const client = await getMsal();
  if (!client) return null;
  const account = client.getAllAccounts()[0];
  if (!account) return null;

  try {
    const result = await client.acquireTokenSilent({ scopes: [API_SCOPE], account });
    return result.accessToken;
  } catch {
    // Silent acquisition fails when consent is missing or the refresh token has
    // expired. Falling back to an interactive prompt is correct here; failing the
    // request would look like the service being down.
    const result = await client.acquireTokenPopup({ scopes: [API_SCOPE] });
    return result.accessToken;
  }
}
