import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox, useLoad } from "../components/ui.jsx";
import { formatDate } from "../lib.js";

export default function Acknowledge() {
  const { data, error, loading, reload } = useLoad(() =>
    api("/work-orders", { params: { status: ["completed"], unacknowledged: true } }),
  );
  const [actionError, setActionError] = useState(null);

  async function ack(id) {
    setActionError(null);
    try {
      await api(`/work-orders/${id}/acknowledge`, { method: "POST" });
      reload();
    } catch (e) {
      setActionError(e.message);
    }
  }

  if (loading) return <p className="muted">Loading…</p>;
  if (error) return <ErrorBox error={error} />;
  return (
    <div className="list">
      <p className="muted">
        Review repairs before driving. Acknowledging confirms you've seen that the defects were fixed.
      </p>
      <ErrorBox error={actionError} />
      {data.length === 0 && <p>Nothing to review.</p>}
      {data.map((wo) => (
        <div key={wo.id} className="card">
          <div className="spread">
            <strong>
              {wo.unit_number} · WO #{wo.id}
            </strong>
            <span className="muted small">Repaired {formatDate(wo.completed_at)}</span>
          </div>
          <ul>
            {wo.defects.map((d) => (
              <li key={d.id}>{d.description}</li>
            ))}
          </ul>
          <p>
            <strong>Mechanic notes:</strong> {wo.repair_notes}
          </p>
          <button className="primary" onClick={() => ack(wo.id)}>
            I've reviewed these repairs
          </button>
        </div>
      ))}
    </div>
  );
}
