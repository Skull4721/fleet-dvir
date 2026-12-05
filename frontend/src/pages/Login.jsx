import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox } from "../components/ui.jsx";

export default function Login({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLogin(await api("/auth/login", { method: "POST", body: { email, password } }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card login" onSubmit={submit}>
      <h1>Fleet DVIR</h1>
      <p className="muted">Vehicle inspections and repair tracking</p>
      <label>
        Email
        <input type="email" autoComplete="username" value={email} required
          onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label>
        Password
        <input type="password" autoComplete="current-password" value={password} required
          onChange={(e) => setPassword(e.target.value)} />
      </label>
      <ErrorBox error={error} />
      <button className="primary" disabled={busy}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
