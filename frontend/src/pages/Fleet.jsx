import { Fragment, useState } from "react";
import { api } from "../api.js";
import { Badge, ErrorBox, useLoad } from "../components/ui.jsx";

function DispatchCheck({ vehicleId }) {
  const { data, error, loading } = useLoad(() => api(`/vehicles/${vehicleId}/dispatch-check`), [vehicleId]);
  if (loading) return <span className="muted small">Checking…</span>;
  if (error) return <ErrorBox error={error} />;
  return (
    <div className={`dispatch ${data.dispatchable ? "go" : "stop"}`}>
      <strong>{data.dispatchable ? "✓ OK to dispatch" : "✕ Do not dispatch"}</strong>
      <ul>
        {data.reasons.map((r) => (
          <li key={r}>{r}</li>
        ))}
        {data.warnings.map((w) => (
          <li key={w} className="muted">
            {w}
          </li>
        ))}
      </ul>
    </div>
  );
}

function AddVehicle({ onAdded }) {
  const blank = { unit_number: "", vin: "", make: "", model: "", year: "", odometer: "" };
  const [form, setForm] = useState(blank);
  const [error, setError] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      await api("/vehicles", {
        method: "POST",
        body: { ...form, year: Number(form.year), odometer: Number(form.odometer || 0) },
      });
      setForm(blank);
      onAdded();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <h3>Add truck</h3>
      <div className="row">
        {["unit_number", "vin", "make", "model", "year", "odometer"].map((k) => (
          <label key={k}>
            {k.replace("_", " ")}
            <input value={form[k]} onChange={set(k)} required={k !== "odometer"} />
          </label>
        ))}
      </div>
      <ErrorBox error={error} />
      <button className="primary">Add truck</button>
    </form>
  );
}

export default function Fleet({ user }) {
  const { data, error, loading, reload } = useLoad(() => api("/vehicles"));
  const [openId, setOpenId] = useState(null);

  if (loading) return <p className="muted">Loading…</p>;
  if (error) return <ErrorBox error={error} />;
  const counts = data.reduce((acc, v) => ({ ...acc, [v.status]: (acc[v.status] || 0) + 1 }), {});

  return (
    <div className="list">
      <div className="stats">
        <div><span>{counts.in_service || 0}</span> in service</div>
        <div><span>{counts.needs_attention || 0}</span> need attention</div>
        <div className="stop-text"><span>{counts.out_of_service || 0}</span> out of service</div>
      </div>
      <table className="table">
        <thead>
          <tr>
            <th>Unit</th>
            <th>Truck</th>
            <th>Odometer</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {data.map((v) => (
            <Fragment key={v.id}>
              <tr onClick={() => setOpenId(openId === v.id ? null : v.id)} className="clickable">
                <td><strong>{v.unit_number}</strong></td>
                <td>{v.year} {v.make} {v.model}</td>
                <td>{v.odometer.toLocaleString()}</td>
                <td><Badge value={v.status} /></td>
              </tr>
              {openId === v.id && (
                <tr>
                  <td colSpan={4}>
                    <DispatchCheck vehicleId={v.id} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      {user.role === "manager" && <AddVehicle onAdded={reload} />}
    </div>
  );
}
