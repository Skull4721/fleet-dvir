import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox, useLoad } from "../components/ui.jsx";
import { buildInspectionPayload, emptyAnswers, validateInspection } from "../lib.js";

export default function NewInspection() {
  const setup = useLoad(() =>
    Promise.all([api("/inspections/checklist"), api("/vehicles")]).then(([checklist, vehicles]) => ({
      checklist,
      vehicles,
    })),
  );
  const [vehicleId, setVehicleId] = useState("");
  const [type, setType] = useState("pre_trip");
  const [odometer, setOdometer] = useState("");
  const [notes, setNotes] = useState("");
  const [answers, setAnswers] = useState(null);
  const [problems, setProblems] = useState([]);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  if (setup.loading) return <p className="muted">Loading checklist…</p>;
  if (setup.error) return <ErrorBox error={setup.error} />;
  const { checklist, vehicles } = setup.data;
  const current = answers || emptyAnswers(checklist);

  const answer = (code, patch) => setAnswers({ ...current, [code]: { ...current[code], ...patch } });
  const allPass = () =>
    setAnswers(Object.fromEntries(checklist.map((i) => [i.code, { passed: true, note: "" }])));

  async function submit(e) {
    e.preventDefault();
    const odo = Number.parseInt(odometer, 10);
    const found = validateInspection(checklist, current, odo, vehicleId);
    setProblems(found);
    if (found.length) return;
    setBusy(true);
    setError(null);
    try {
      const payload = buildInspectionPayload({ vehicleId, type, odometer: odo, notes }, checklist, current);
      setResult(await api("/inspections", { method: "POST", body: payload }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    const critical = result.defects.some((d) => d.severity === "critical");
    return (
      <div className={`card ${critical ? "card-danger" : "card-ok"}`}>
        <h2>Inspection #{result.id} submitted</h2>
        {result.defects.length === 0 && <p>No defects. Truck is good to go.</p>}
        {result.defects.length > 0 && (
          <>
            <p>
              {critical
                ? "Critical defect reported: this truck is now OUT OF SERVICE until the shop repairs it."
                : "Minor defects reported. The shop has a work order."}
            </p>
            <ul>
              {result.defects.map((d) => (
                <li key={d.id}>
                  <strong>{d.severity}:</strong> {d.description}
                </li>
              ))}
            </ul>
          </>
        )}
        <button className="primary" onClick={() => { setResult(null); setAnswers(null); setOdometer(""); setNotes(""); }}>
          Start another inspection
        </button>
      </div>
    );
  }

  return (
    <form className="card" onSubmit={submit}>
      <h2>Driver vehicle inspection</h2>
      <div className="row">
        <label>
          Truck
          <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)}>
            <option value="">Select…</option>
            {vehicles.map((v) => (
              <option key={v.id} value={v.id}>
                {v.unit_number} · {v.make} {v.model}
                {v.status === "out_of_service" ? " (OUT OF SERVICE)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label>
          Type
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="pre_trip">Pre-trip</option>
            <option value="post_trip">Post-trip</option>
          </select>
        </label>
        <label>
          Odometer
          <input inputMode="numeric" value={odometer} onChange={(e) => setOdometer(e.target.value.replace(/\D/g, ""))} />
        </label>
      </div>

      <div className="checklist-head">
        <h3>Checklist</h3>
        <button type="button" className="link" onClick={allPass}>
          Mark all OK
        </button>
      </div>
      <ul className="checklist">
        {checklist.map((item) => {
          const a = current[item.code];
          return (
            <li key={item.code} className={a.passed === false ? "failed" : ""}>
              <div className="check-row">
                <span>
                  {item.label}
                  {item.severity === "critical" && <span className="tag">safety-critical</span>}
                </span>
                <span className="toggle">
                  <button type="button" className={a.passed === true ? "ok active" : "ok"}
                    onClick={() => answer(item.code, { passed: true })}>OK</button>
                  <button type="button" className={a.passed === false ? "bad active" : "bad"}
                    onClick={() => answer(item.code, { passed: false })}>Defect</button>
                </span>
              </div>
              {a.passed === false && (
                <input placeholder="What's wrong? (required)" value={a.note}
                  onChange={(e) => answer(item.code, { note: e.target.value })} />
              )}
            </li>
          );
        })}
      </ul>

      <label>
        Remarks (optional)
        <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>

      {problems.length > 0 && (
        <ul className="error">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      <ErrorBox error={error} />
      <button className="primary" disabled={busy}>
        {busy ? "Submitting…" : "Submit inspection"}
      </button>
    </form>
  );
}
