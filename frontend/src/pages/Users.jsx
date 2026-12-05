import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox, useLoad } from "../components/ui.jsx";

export default function Users({ user: me }) {
  const { data, error, loading, reload } = useLoad(() => api("/users"));
  const blank = { email: "", full_name: "", role: "driver", password: "" };
  const [form, setForm] = useState(blank);
  const [formError, setFormError] = useState(null);

  async function create(e) {
    e.preventDefault();
    setFormError(null);
    try {
      await api("/users", { method: "POST", body: form });
      setForm(blank);
      reload();
    } catch (err) {
      setFormError(err.message);
    }
  }

  async function toggle(u) {
    try {
      await api(`/users/${u.id}/${u.is_active ? "deactivate" : "activate"}`, { method: "POST" });
      reload();
    } catch (err) {
      setFormError(err.message);
    }
  }

  if (loading) return <p className="muted">Loading…</p>;
  if (error) return <ErrorBox error={error} />;
  return (
    <div className="list">
      <table className="table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Email</th>
            <th>Role</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {data.map((u) => (
            <tr key={u.id} className={u.is_active ? "" : "muted"}>
              <td>{u.full_name}</td>
              <td>{u.email}</td>
              <td>{u.role}</td>
              <td>
                {u.id !== me.id && (
                  <button className="link" onClick={() => toggle(u)}>
                    {u.is_active ? "Deactivate" : "Reactivate"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <form className="card" onSubmit={create}>
        <h3>Add user</h3>
        <div className="row">
          <label>
            Name
            <input value={form.full_name} required onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </label>
          <label>
            Email
            <input type="email" value={form.email} required onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          <label>
            Role
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="driver">Driver</option>
              <option value="mechanic">Mechanic</option>
              <option value="manager">Manager</option>
            </select>
          </label>
          <label>
            Temporary password (12+ chars)
            <input type="password" minLength={12} value={form.password} required autoComplete="new-password"
              onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </label>
        </div>
        <ErrorBox error={formError} />
        <button className="primary">Create user</button>
      </form>
    </div>
  );
}
