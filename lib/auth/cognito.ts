"use client";

import { Amplify } from "aws-amplify";
import { confirmSignIn, fetchAuthSession, getCurrentUser, signIn as amplifySignIn, signOut as amplifySignOut } from "aws-amplify/auth";

const poolId = process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID;
const clientId = process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID;

if (poolId && clientId) {
  Amplify.configure({
    Auth: { Cognito: { userPoolId: poolId, userPoolClientId: clientId } },
  });
}

export async function signIn(email: string, password: string): Promise<{ challenge: boolean }> {
  if (email.trim().toLowerCase() !== "aman.velorion@gmail.com") {
    throw new Error("Access denied.");
  }
  const result = await amplifySignIn({ username: email.trim(), password });
  return { challenge: result.nextStep.signInStep === "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED" };
}

export async function completeNewPassword(password: string) {
  await confirmSignIn({ challengeResponse: password });
}

export async function getCurrentSession(): Promise<boolean> {
  try {
    await getCurrentUser();
    return true;
  } catch {
    return false;
  }
}

export async function getIdToken() {
  try {
    const session = await fetchAuthSession();
    return session.tokens?.idToken?.toString() ?? null;
  } catch {
    return null;
  }
}

export async function signOut() {
  try {
    await amplifySignOut();
  } finally {
    await fetch("/api/auth/session", { method: "DELETE", credentials: "same-origin" });
  }
}
