import { useState } from "react";
import type { FormEvent } from "react";

type Props = {
  identity: { username: string; display_name: string; csrf: string };
  onCancel: () => void;
  onChanged: (username: string) => void;
  onExpired: () => void;
};

export default function AccountSettings({ identity, onCancel, onChanged, onExpired }: Props) {
  const [username, setUsername] = useState(identity.username);
  const [displayName, setDisplayName] = useState(identity.display_name);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const input = "mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-slate-900";

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (newPassword !== confirmation) {
      setError("The new passwords do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/v1/auth/account", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Content-Type": "application/json", "X-PTBiz-CSRF": identity.csrf },
        body: JSON.stringify({
          username: username.trim(),
          display_name: displayName.trim(),
          current_password: currentPassword,
          new_password: newPassword || null,
        }),
      });
      if (response.ok) {
        const saved = await response.json() as { username: string };
        onChanged(saved.username);
      } else if (response.status === 401) {
        onExpired();
      } else {
        const messages: Record<number, string> = {
          400: "Current password is incorrect.",
          403: "Request verification failed. Sign out and sign in again.",
          409: "This username is already in use.",
          422: "Check your username, display name, password length, or whether anything changed.",
          429: "Too many attempts. Wait one minute and try again.",
        };
        setError(messages[response.status] ?? "Unable to save account settings. Try again.");
      }
    } catch {
      setError("Cannot connect to PTBiz.");
    } finally {
      setCurrentPassword(""); setNewPassword(""); setConfirmation(""); setBusy(false);
    }
  }

  return <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900">
    <section className="mx-auto max-w-xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-6 flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#163653]">Account settings</h1>
          <p className="mt-1 text-sm text-slate-500">Manage your own PTBiz account.</p>
        </div>
        <button type="button" onClick={onCancel} disabled={busy} className="rounded-md border border-slate-300 px-3 py-2 text-sm disabled:opacity-50">Back</button>
      </div>
      <form onSubmit={event => void save(event)} className="space-y-4">
        <label className="block text-sm font-medium">Username
          <input className={input} required minLength={3} maxLength={64} autoComplete="username"
            value={username} onChange={event => setUsername(event.target.value)} disabled={busy}/>
          <span className="mt-1 block text-xs text-slate-500">3–64 English letters, numbers, dots, underscores or hyphens.</span>
        </label>
        <label className="block text-sm font-medium">Display name
          <input className={input} required maxLength={120} value={displayName}
            onChange={event => setDisplayName(event.target.value)} disabled={busy}/>
        </label>
        <div className="border-t border-slate-200 pt-4">
          <h2 className="font-medium">Change password (optional)</h2>
          <p className="mt-1 text-xs text-slate-500">Leave both new password fields blank to keep your current password.</p>
        </div>
        <label className="block text-sm font-medium">New password
          <input className={input} type="password" autoComplete="new-password" minLength={12} maxLength={128}
            value={newPassword} onChange={event => setNewPassword(event.target.value)} disabled={busy}/>
        </label>
        <label className="block text-sm font-medium">Confirm new password
          <input className={input} type="password" autoComplete="new-password" maxLength={128}
            value={confirmation} onChange={event => setConfirmation(event.target.value)} disabled={busy}/>
        </label>
        <label className="block border-t border-slate-200 pt-4 text-sm font-medium">Current password
          <input className={input} type="password" autoComplete="current-password" required maxLength={128}
            value={currentPassword} onChange={event => setCurrentPassword(event.target.value)} disabled={busy}/>
          <span className="mt-1 block text-xs text-slate-500">Required to confirm your identity for any change.</span>
        </label>
        {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <p className="rounded-md bg-slate-50 p-3 text-sm text-slate-600">Saving signs you out on every device. Sign in again with your updated account details.</p>
        <button type="submit" disabled={busy} className="w-full rounded-md bg-[#163653] px-4 py-2.5 font-medium text-white hover:bg-[#20496D] disabled:opacity-50">
          {busy ? "Saving…" : "Save account settings"}
        </button>
      </form>
    </section>
  </main>;
}
