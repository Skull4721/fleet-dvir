import { useEffect, useState } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api.js";
import { navFor } from "./lib.js";
import Acknowledge from "./pages/Acknowledge.jsx";
import Audit from "./pages/Audit.jsx";
import Fleet from "./pages/Fleet.jsx";
import Login from "./pages/Login.jsx";
import MyInspections from "./pages/MyInspections.jsx";
import NewInspection from "./pages/NewInspection.jsx";
import Users from "./pages/Users.jsx";
import WorkOrders from "./pages/WorkOrders.jsx";

const PAGES = {
  inspect: NewInspection,
  "my-inspections": MyInspections,
  acknowledge: Acknowledge,
  "work-orders": WorkOrders,
  fleet: Fleet,
  audit: Audit,
  users: Users,
};

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(tokenStore.get()));
  const [page, setPage] = useState(null);

  const logout = () => {
    tokenStore.set(null);
    setUser(null);
    setPage(null);
  };

  useEffect(() => {
    setUnauthorizedHandler(logout);
    if (!tokenStore.get()) return;
    api("/auth/me")
      .then(setUser)
      .catch(logout)
      .finally(() => setChecking(false));
  }, []);

  if (checking) return <p className="center muted">Loading…</p>;
  if (!user) {
    return (
      <Login
        onLogin={({ access_token, user: u }) => {
          tokenStore.set(access_token);
          setUser(u);
        }}
      />
    );
  }

  const nav = navFor(user.role);
  const current = page && nav.some(([k]) => k === page) ? page : nav[0]?.[0];
  const Page = PAGES[current];

  return (
    <div className="shell">
      <header className="topbar">
        <strong>Fleet DVIR</strong>
        <span className="muted small">
          {user.full_name} · {user.role}
        </span>
        <button className="link" onClick={logout}>
          Sign out
        </button>
      </header>
      <nav className="tabs">
        {nav.map(([key, label]) => (
          <button key={key} className={key === current ? "active" : ""} onClick={() => setPage(key)}>
            {label}
          </button>
        ))}
      </nav>
      <main className="content">{Page && <Page user={user} />}</main>
    </div>
  );
}
