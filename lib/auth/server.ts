import "server-only";
import { createRemoteJWKSet, jwtVerify } from "jose";

const authorizedEmail = process.env.AUTHORIZED_EMAIL ?? "aman.velorion@gmail.com";
const region = process.env.NEXT_PUBLIC_COGNITO_REGION;
const poolId = process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID;
const clientId = process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID;

export type AuthorizedIdentity = {
  email: string;
  sub: string;
};

const SESSION_COOKIE = "fynlop_id_token";

function getCookieToken(request: Request) {
  const cookies = request.headers.get("cookie")?.split(";") ?? [];
  const entry = cookies.find((cookie) => cookie.trim().startsWith(`${SESSION_COOKIE}=`));
  return entry ? entry.trim().slice(SESSION_COOKIE.length + 1) : null;
}

export async function verifyAuthorizedToken(token: string): Promise<AuthorizedIdentity> {
  if (!region || !poolId || !clientId) throw new Error("Authentication configuration is incomplete.");
  const issuer = `https://cognito-idp.${region}.amazonaws.com/${poolId}`;
  const jwks = createRemoteJWKSet(new URL(`${issuer}/.well-known/jwks.json`));
  const { payload } = await jwtVerify(token, jwks, { issuer, audience: clientId });

  const email = typeof payload.email === "string" ? payload.email.toLowerCase() : "";
  const emailVerified = payload.email_verified === true || payload.email_verified === "true";
  const sub = typeof payload.sub === "string" ? payload.sub : "";
  if (email !== authorizedEmail.toLowerCase() || !emailVerified || !sub) throw new Error("Forbidden");
  return { email, sub };
}

export async function requireAuthorizedIdentity(request: Request): Promise<AuthorizedIdentity> {
  const header = request.headers.get("authorization");
  const token = header?.startsWith("Bearer ") ? header.slice(7) : getCookieToken(request);
  if (!token) throw new Error("Unauthorized");
  return verifyAuthorizedToken(token);
}
