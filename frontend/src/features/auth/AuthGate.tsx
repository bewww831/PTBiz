import AccountSettings from "./AccountSettings";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import api from "@/services/api";

// Same-origin Vite proxy; no credentials ever travel to an arbitrary API URL.
api.defaults.baseURL = "/api/v1";
api.defaults.withCredentials = true;

interface Identity {
  id: string;
  username: string;
  display_name: string;
  csrf: string;
  expires_at: number;
}

async function authRequest(path: string, data?: unknown, csrf?: string) {
  return fetch("/api/v1/auth/" + path, {
    method: data === undefined ? "GET" : "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      ...(data === undefined ? {} : { "Content-Type": "application/json" }),
      ...(csrf ? { "X-PTBiz-CSRF": csrf } : {}),
    },
    ...(data === undefined ? {} : { body: JSON.stringify(data) }),
  });
}

export default function AuthGate({
  children, onSessionEnd,
}: { children: ReactNode; onSessionEnd: () => void }) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const current = useRef<Identity | null>(null);
  const [checking, setChecking] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showAccount, setShowAccount] = useState(false);
  const [notice, setNotice] = useState("");
  const updateIdentity = useCallback((next: Identity | null) => {
    if (next === null) { onSessionEnd(); setShowAccount(false); }
    current.current = next;
    setIdentity(next);
  }, [onSessionEnd]);

  useEffect(() => {
    let cancelled = false;
    const requests = api.interceptors.request.use(config => {
      const session = current.current;
      if (session) {
        // Reject absolute or overridden API locations rather than leaking CSRF.
        const target = new URL(config.url ?? "", window.location.origin + "/api/v1/");
        if (target.origin !== window.location.origin ||
            (config.baseURL && config.baseURL !== "/api/v1")) {
          throw new Error("PTBiz requires its same-origin API.");
        }
        config.headers.set("X-PTBiz-CSRF", session.csrf);
      }
      return config;
    });
    const responses = api.interceptors.response.use(response => response, reason => {
      if (reason?.response?.status === 401 && current.current) {
        updateIdentity(null);
        setError("Your session ended. Please sign in again.");
      }
      return Promise.reject(reason);
    });
    void authRequest("session").then(async response => {
      if (cancelled) return;
      if (response.ok) {
        const user = await response.json() as Identity;
        if (!cancelled) updateIdentity(user);
      } else if (response.status === 401) {
        updateIdentity(null);
      } else {
        setError("Authentication unavailable. Check the backend and migration.");
      }
    }).catch(() => {
      if (!cancelled) setError("Cannot connect to PTBiz. Start the backend first.");
    }).finally(() => {
      if (!cancelled) setChecking(false);
    });
    return () => {
      cancelled = true;
      api.interceptors.request.eject(requests);
      api.interceptors.response.eject(responses);
    };
  }, [updateIdentity]);

  useEffect(() => {
    if (!identity) return;
    const timer = window.setTimeout(() => {
      if (current.current?.csrf === identity.csrf) {
        updateIdentity(null);
        setError("Your session ended. Please sign in again.");
      }
    }, Math.max(0, identity.expires_at * 1000 - Date.now()));
    return () => window.clearTimeout(timer);
  }, [identity, updateIdentity]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authRequest("login", { username, password });
      if (response.ok) {
        updateIdentity(await response.json() as Identity);
        setPassword("");
      } else {
        setError(response.status === 401 ? "Incorrect username or password."
          : response.status === 429 ? "Too many attempts. Wait one minute."
          : "Unable to sign in. Check the backend and installation.");
      }
    } catch {
      setError("Cannot connect to PTBiz.");
    } finally { setBusy(false); }
  }

  async function logout() {
    if (busy || !identity) return;
    setBusy(true); setError("");
    try {
      const response = await authRequest("logout", {}, identity.csrf);
      if (response.ok || response.status === 401) {
        updateIdentity(null); setPassword("");
      } else setError("Sign-out failed. Please try again.");
    } catch { setError("Sign-out failed. Check your connection."); }
    finally { setBusy(false); }
  }

  if (checking) return <main className="grid min-h-screen place-items-center bg-slate-50 text-slate-600">Checking session…</main>;
  if (identity) return <>
    <div className="flex flex-wrap items-center justify-end gap-3 border-b border-slate-200 bg-white px-5 py-2 text-sm text-slate-700">
      <span className="font-medium">{identity.display_name}</span>
      <button type="button" disabled={busy} onClick={() => setShowAccount(value => !value)} className="rounded-md border border-slate-300 px-3 py-1.5 hover:bg-slate-50 disabled:opacity-50">Account settings</button>
      <button className="rounded-md border border-slate-300 px-3 py-1.5 hover:bg-slate-50 disabled:opacity-50"
        type="button" disabled={busy} onClick={() => void logout()}>{busy ? "Signing out…" : "Sign out"}</button>
      {error && <span className="text-red-700" role="alert">{error}</span>}
    </div>
    {showAccount ? <AccountSettings identity={identity}
      onCancel={() => setShowAccount(false)}
      onExpired={() => { updateIdentity(null); setError("Your session ended. Please sign in again."); }}
      onChanged={name => { updateIdentity(null); setUsername(name); setPassword(""); setError(""); setNotice("Account updated. Sign in again."); }}/> : children}
  </>;
  return <main className="grid min-h-screen place-items-center bg-slate-100 p-5 text-slate-900">
    <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
      <div className="mb-7">
        <p className="text-2xl font-semibold tracking-tight text-[#163653]">PTBiz</p>
        <h1 className="mt-6 text-xl font-semibold">Sign in</h1>
        <p className="mt-1 text-sm text-slate-500">Company workspace</p>
      </div>
      {notice && <p role="status" className="mb-4 rounded-md bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
      <form className="space-y-4" onSubmit={event => void login(event)}>
        <label className="block text-sm font-medium">Username
          <input className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-slate-900" autoComplete="username"
            maxLength={64} required value={username} onChange={event => setUsername(event.target.value)} disabled={busy}/>
        </label>
        <label className="block text-sm font-medium">Password
          <input className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-slate-900" type="password"
            autoComplete="current-password" maxLength={128} required value={password} onChange={event => setPassword(event.target.value)} disabled={busy}/>
        </label>
        {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <button type="submit" disabled={busy} className="w-full rounded-md bg-[#163653] px-4 py-2.5 font-medium text-white hover:bg-[#20496D] disabled:opacity-50">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </section>
  </main>;
}
