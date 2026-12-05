import { useCallback, useEffect, useState } from "react";
import { STATUS_LABEL } from "../lib.js";

export function Badge({ value }) {
  return <span className={`badge badge-${value}`}>{STATUS_LABEL[value] || value}</span>;
}

export function ErrorBox({ error }) {
  return error ? (
    <p className="error" role="alert">
      {error}
    </p>
  ) : null;
}

/** Load data from an async function; returns {data, error, loading, reload}. */
export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const load = useCallback(fn, deps);
  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: true }));
    load()
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((e) => setState({ data: null, error: e.message, loading: false }));
  }, [load]);
  useEffect(reload, [reload]);
  return { ...state, reload };
}
