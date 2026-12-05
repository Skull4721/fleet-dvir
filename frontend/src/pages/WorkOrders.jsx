import { useState } from "react";
import { api } from "../api.js";
import { Badge, ErrorBox, useLoad } from "../components/ui.jsx";
import { formatDate } from "../lib.js";

const FILTERS = {
  active: ["open", "in_progress"],
  completed: ["completed"],
  cancelled: ["cancelled"],
};

function WorkOrderCard({ wo, role, onChanged }) {
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function act(action) {
    setBusy(true);
    setError(null);
    try {
      await api(`/work-orders/${wo.id}/transition`, { method: "POST", body: { action, notes: notes || null } });
      setNotes("");
      onChanged();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const canWork = role === "mechanic";
  const canCancel = role === "manager" && ["open", "in_progress"].includes(wo.status);
  const needsNotes = (canWork && wo.status === "in_progress") || canCancel;

  return (
    <div className={`card ${wo.priority === "high" && wo.status !== "completed" ? "card-danger" : ""}`}>
      <div className="spread">
        <strong>
          WO #{wo.id} · {wo.unit_number}
        </strong>
        <span>
          {wo.priority === "high" && <span className="badge badge-critical">HIGH</span>} <Badge value={wo.status} />
        </span>
      </div>
      <p className="muted small">Opened {formatDate(wo.created_at)}</p>
      <ul>
        {wo.defects.map((d) => (
          <li key={d.id}>
            <span className={`badge badge-${d.severity}`}>{d.severity}</span> {d.description}
          </li>
        ))}
      </ul>
      {wo.repair_notes && (
        <p>
          <strong>Repair:</strong> {wo.repair_notes}
        </p>
      )}
      {wo.cancel_reason && (
        <p>
          <strong>Cancelled:</strong> {wo.cancel_reason}
        </p>
      )}

      {needsNotes && (
        <textarea rows={2} placeholder={canCancel ? "Reason for cancelling" : "What was repaired?"}
          value={notes} onChange={(e) => setNotes(e.target.value)} />
      )}
      <ErrorBox error={error} />
      <div className="actions">
        {canWork && wo.status === "open" && (
          <button className="primary" disabled={busy} onClick={() => act("start")}>Start repair</button>
        )}
        {canWork && wo.status === "in_progress" && (
          <button className="primary" disabled={busy} onClick={() => act("complete")}>Mark repaired</button>
        )}
        {canCancel && (
          <button className="danger" disabled={busy} onClick={() => act("cancel")}>Cancel work order</button>
        )}
      </div>
    </div>
  );
}

export default function WorkOrders({ user }) {
  const [filter, setFilter] = useState("active");
  const { data, error, loading, reload } = useLoad(
    () => api("/work-orders", { params: { status: FILTERS[filter] } }),
    [filter],
  );

  return (
    <div className="list">
      <div className="segmented">
        {Object.keys(FILTERS).map((f) => (
          <button key={f} className={f === filter ? "active" : ""} onClick={() => setFilter(f)}>
            {f}
          </button>
        ))}
      </div>
      {loading && <p className="muted">Loading…</p>}
      <ErrorBox error={error} />
      {data && data.length === 0 && <p className="muted">No work orders.</p>}
      {data?.map((wo) => (
        <WorkOrderCard key={wo.id} wo={wo} role={user.role} onChanged={reload} />
      ))}
    </div>
  );
}
