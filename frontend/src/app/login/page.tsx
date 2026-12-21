"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { getApiBaseUrl } from "@/lib/api/client";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${getApiBaseUrl()}/auth/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) {
        setError(response.status === 429 ? "Too many attempts. Try again shortly." : "Sign in failed.");
        return;
      }
      setPassword("");
      router.replace("/");
      router.refresh();
    } catch {
      setError("Sign in is unavailable. Try again shortly.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-8 shadow-lg space-y-5">
        <div>
          <p className="text-sm font-semibold text-[var(--accent-primary)]">DriftLens</p>
          <h1 className="mt-2 text-2xl font-semibold">Owner sign in</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">Access your monitoring workspace.</p>
        </div>
        <div className="space-y-2">
          <label htmlFor="username" className="block text-sm font-medium">Username</label>
          <input id="username" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg-app)] px-3 py-2" />
        </div>
        <div className="space-y-2">
          <label htmlFor="password" className="block text-sm font-medium">Password</label>
          <input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg-app)] px-3 py-2" />
        </div>
        {error && <p role="alert" className="text-sm text-[var(--status-critical)]">{error}</p>}
        <button type="submit" disabled={busy} className="w-full rounded-md bg-[var(--accent-primary)] px-4 py-2 font-semibold text-[var(--accent-fg)] disabled:opacity-60">{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </div>
  );
}
