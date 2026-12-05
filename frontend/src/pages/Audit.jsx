import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox, useLoad } from "../components/ui.jsx";
import { formatDate } from "../lib.js";

const TYPES = ["", "inspection", "work_order", "vehicle", "user"];

function Change({ before, after }) {
  if (!before && !after) return null;
  const keys = [...new Set([...Object.keys(before || {}), ...Object.keys(after || {})])];
  return (
    <ul className="diff">
      {keys.map((k) => {
        const b = before?.[k];
        const a = after?.[k];
        if (JSON.stringify(a) === JSON.stringify(b)) return null;
        return (
          <li key={k}>
            <code>{k}</code>: {before && <del>{JSON.stringify(b)}</del>} {after && <ins>{JSON.stringify(a)}</ins>}
          </li>
        );
      })}
    </ul>
  );
}

export default function Audit() {
  const [entityType, setEntityType] = useState("");
  const { data, error, loading } = useLoad(
    () => api("/audit", { params: { entity_type: entityType, limit: 200 } }),
    [entityType],
  );

  return (
    <div className="list">
      <p className="muted">
        Append-only record of every change. The database rejects edits and deletes to this table.
      </p>
      <label className="inline">
        Show
        <select value={entityType} onChange={(e) => setEntityType(e.target.value)}>
          {TYPES.map((t) => (
            <option key={t} value={t}>
              {t ? t.replace("_", " ") : "everything"}
            </option>
          ))}
        </select>
      </label>
      {loading && <p className="muted">Loading…</p>}
      <ErrorBox error={error} />
      {data && (
        <table className="table">
          <thead>
            <tr>
              <th>When</th>
              <th>Who</th>
              <th>Action</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {data.map((e) => (
              <tr key={e.id}>
                <td className="small">{formatDate(e.at)}</td>
                <td className="small">
                  #{e.actor_id} {e.actor_role}
                </td>
                <td>
                  <code>{e.action}</code> {e.entity_type} #{e.entity_id}
                </td>
                <td>
                  <Change before={e.before} after={e.after} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
