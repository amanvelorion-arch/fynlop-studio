"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { getIdToken, signIn, completeNewPassword } from "@/lib/auth/cognito";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [needsNewPassword, setNeedsNewPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const searchParams = new URLSearchParams(window.location.search);
    const studioReturn = searchParams.get("studio_return");
    if (searchParams.get("denied") === "1") {
      window.setTimeout(() => setError("Access denied. This private studio is restricted to its authorized account."), 0);
    }
    let active = true;
    void getIdToken().then(async (token) => {
      if (!token) return;
      const response = await fetch("/api/auth/session", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (active && response.ok) {
        if (studioReturn?.startsWith("https://studio.fynlop.com/")) {
          window.location.assign(studioReturn);
        } else {
          router.replace("/studio");
        }
      }
      else if (active && response.status === 403) {
        setError("Access denied. This private studio is restricted to its authorized account.");
      }
    }).catch(() => {
      if (active) setError("Unable to validate the existing session. Please sign in again.");
    });
    return () => { active = false; };
  }, [router]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      if (needsNewPassword) {
        await completeNewPassword(newPassword);
      } else {
        const result = await signIn(email, password);
        if (result.challenge) {
          setNeedsNewPassword(true);
          setLoading(false);
          return;
        }
      }
      const token = await getIdToken();
      if (!token) throw new Error("Authentication completed without a session token.");
      const response = await fetch("/api/auth/session", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const result = await response.json() as { error?: string };
        throw new Error(result.error ?? "Unable to establish a secure session.");
      }
      const studioReturn = new URLSearchParams(window.location.search).get("studio_return");
      if (studioReturn?.startsWith("https://studio.fynlop.com/")) {
        window.location.assign(studioReturn);
      } else {
        router.replace("/studio");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <Image src="/fynlop-logo.png" alt="Fynlop" width={340} height={180} priority className="login-logo" />
        <div className="login-heading">
          <span className="eyebrow">PRIVATE WORKSTATION</span>
          <h1>{needsNewPassword ? "Set a new password" : "Welcome back"}</h1>
          <p>{needsNewPassword ? "Complete secure account setup." : "Sign in to Fynlop AI Studio."}</p>
        </div>
        <form onSubmit={handleSubmit} className="login-form">
          {!needsNewPassword && (
            <>
              <label htmlFor="email">Email</label>
              <input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" required />
              <label htmlFor="password">Password</label>
              <input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
            </>
          )}
          {needsNewPassword && (
            <>
              <label htmlFor="new-password">New password</label>
              <input id="new-password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} autoComplete="new-password" minLength={12} required />
            </>
          )}
          {error && <div className="login-error" role="alert">{error}</div>}
          <button className="gold-button" type="submit" disabled={loading}>
            {loading ? "Authenticating..." : needsNewPassword ? "Continue" : "Enter Studio"}
          </button>
        </form>
      </section>
    </main>
  );
}
