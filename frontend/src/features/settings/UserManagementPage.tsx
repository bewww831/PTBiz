import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import axios from "axios";
import api from "@/services/api";

type User = {
  id: string; username: string; display_name: string;
  is_active: boolean; is_owner: boolean;
};

const input = "mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-slate-900";
const button = "rounded-md bg-[#163653] px-3 py-2 text-sm font-medium text-white disabled:opacity-50";

function message(error: unknown) {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
  }
  return "User management request failed.";
}

export default function UserManagementPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [mode, setMode] = useState<"closed" | "create" | "edit">("closed");
  const [target, setTarget] = useState<User | null>(null);
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [active, setActive] = useState(true);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [ownerPassword, setOwnerPassword] = useState("");

  const load = useCallback(async () => {
    try {
      const response = await api.get<User[]>("/auth/users");
      setUsers(response.data);
    } catch (e) { setError(message(e)); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => {
  let cancelled = false;

  void api.get<User[]>("/auth/users")
    .then(response => {
      if (!cancelled) setUsers(response.data);
    })
    .catch(error => {
      if (!cancelled) setError(message(error));
    })
    .finally(() => {
      if (!cancelled) setLoading(false);
    });

  return () => {
    cancelled = true;
  };
}, []);

  function start(user?: User) {
    setTarget(user ?? null);
    setMode(user ? "edit" : "create");
    setUsername(user?.username ?? "");
    setName(user?.display_name ?? "");
    setActive(user?.is_active ?? true);
    setPassword(""); setConfirmation(""); setOwnerPassword("");
    setError(""); setNotice("");
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (password !== confirmation) { setError("Passwords do not match."); return; }
    if (mode === "create" && password.length < 12) {
      setError("Choose a password at least 12 characters long."); return;
    }
    if (mode === "edit" && !target) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const base = { username: username.trim(), display_name: name.trim(), owner_password: ownerPassword };
      if (mode === "create") {
        await api.post("/auth/users", { ...base, password });
      } else if (target) {
        await api.patch("/auth/users/" + encodeURIComponent(target.id), {
          ...base, is_active: active, new_password: password || null,
        });
      }
      setMode("closed"); setNotice("Account saved.");
      await load();
    } catch (e) { setError(message(e)); }
    finally {
      setPassword(""); setConfirmation(""); setOwnerPassword(""); setBusy(false);
    }
  }

  return <section className="space-y-4">
    <div className="flex items-center justify-between gap-3">
      <div><h2 className="text-lg font-semibold">User management</h2>
        <p className="text-sm text-slate-600">Manage staff accounts. Owner accounts use Account settings.</p></div>
      <button type="button" className={button} disabled={busy} onClick={() => start()}>Add User</button>
    </div>
    {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    {notice && <p role="status" className="rounded-md bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-left text-sm"><thead className="bg-slate-50"><tr>
        {["Username", "Name", "Role", "Status", "Action"].map(h => <th key={h} className="p-3">{h}</th>)}
      </tr></thead><tbody>
        {users.map(u => <tr key={u.id} className="border-t border-slate-200">
          <td className="p-3">{u.username}</td><td className="p-3">{u.display_name}</td>
          <td className="p-3">{u.is_owner ? "Owner" : "Staff"}</td>
          <td className="p-3">{u.is_active ? "Active" : "Inactive"}</td>
          <td className="p-3">{!u.is_owner && <button type="button" className="rounded border px-3 py-1" disabled={busy} onClick={() => start(u)}>Edit</button>}</td>
        </tr>)}
      </tbody></table>
      {loading && <p className="p-4 text-sm">Loading users…</p>}
      {!loading && users.length === 0 && <p className="p-4 text-sm">No users available.</p>}
    </div>
    {mode !== "closed" && <form className="space-y-4 rounded-lg border border-slate-200 bg-white p-5" onSubmit={e => void save(e)}>
      <h3 className="font-semibold">{mode === "create" ? "Add staff account" : "Edit staff account"}</h3>
      <fieldset disabled={busy} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">Username<input className={input} value={username} onChange={e => setUsername(e.target.value)} required minLength={3} maxLength={64}/></label>
          <label className="text-sm">Display name<input className={input} value={name} onChange={e => setName(e.target.value)} required maxLength={120}/></label>
        </div>
        {mode === "edit" && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={active} onChange={e => setActive(e.target.checked)}/>Active account</label>}
        <label className="block text-sm">{mode === "create" ? "Temporary password" : "New password (optional)"}
          <input className={input} type="password" autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} required={mode === "create"} minLength={12} maxLength={128}/></label>
        <label className="block text-sm">Confirm password<input className={input} type="password" autoComplete="new-password" value={confirmation} onChange={e => setConfirmation(e.target.value)} required={mode === "create" || Boolean(password)} maxLength={128}/></label>
        <label className="block text-sm">Your owner password<input className={input} type="password" autoComplete="current-password" value={ownerPassword} onChange={e => setOwnerPassword(e.target.value)} required maxLength={128}/></label>
        <p className="text-xs text-slate-500">Staff account changes revoke the staff member's existing sessions. Share temporary passwords privately and ask staff to change them after signing in.</p>
      </fieldset>
      <div className="flex gap-2"><button type="submit" className={button} disabled={busy}>{busy ? "Saving…" : "Save User"}</button>
      <button type="button" className="rounded border px-3 py-2 text-sm" disabled={busy} onClick={() => { setMode("closed"); setPassword(""); setConfirmation(""); setOwnerPassword(""); }}>Cancel</button></div>
    </form>}
  </section>;
}
