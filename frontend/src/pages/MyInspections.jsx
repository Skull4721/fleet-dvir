import { api } from "../api.js";
import { ErrorBox, useLoad } from "../components/ui.jsx";
import { formatDate } from "../lib.js";

export default function MyInspections() {
  const { data, error, loading } = useLoad(() => Promise.all([api("/inspections"), api("/vehicles")]));
  if (loading) return <p className="muted">Loading…</p>;
  if (error) return <ErrorBox error={error} />;
  const [inspections, vehicles] = data;
  const unit = Object.fromEntries(vehicles.map((v) => [v.id, v.unit_number]));

  if (!inspections.length) return <p className="muted">No inspections yet.</p>;
  return (
    <div className="list">
      {inspections.map((i) => (
        <div key={i.id} className="card">
          <div className="spread">
            <strong>
              {unit[i.vehicle_id] || `Vehicle ${i.vehicle_id}`} · {i.type === "pre_trip" ? "Pre-trip" : "Post-trip"}
            </strong>
            <span className="muted small">{formatDate(i.created_at)}</span>
          </div>
          <p className="muted small">Odometer {i.odometer.toLocaleString()}</p>
          {i.defects.length === 0 ? (
            <p>No defects</p>
          ) : (
            <ul>
              {i.defects.map((d) => (
                <li key={d.id}>
                  <span className={`badge badge-${d.severity}`}>{d.severity}</span> {d.description}{" "}
                  <span className="muted small">({d.status})</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}
