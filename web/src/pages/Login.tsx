import { useState, type FormEvent } from "react";
import { api, session } from "../api";
import { Logo } from "../components/Logo";

export function Login({ demoPassword, onDone }: { demoPassword?: string | null; onDone: () => void }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<{ token: string; name: string }>("/login", { name, password });
      session.save(r.token, r.name);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center p-4">
      <form onSubmit={submit} className="card w-full max-w-sm p-6">
        <h1 className="text-xl"><Logo size={32} /></h1>
        <p className="mt-1 mb-5 text-muted">Sign in to the delivery desk.</p>
        <label className="label" htmlFor="name">Your name</label>
        <input id="name" className="field" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required maxLength={60} />
        <label className="label mt-3" htmlFor="password">Desk password</label>
        <input id="password" type="password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        {error && <p role="alert" className="mt-3 text-bad">{error}</p>}
        <button className="btn btn-main mt-5 w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {demoPassword && (
          <p className="mt-4 text-[13px] text-muted">Demo with sandbox data. Password: <code className="rounded bg-canvas px-1 py-0.5 text-ink">{demoPassword}</code></p>
        )}
      </form>
    </div>
  );
}
