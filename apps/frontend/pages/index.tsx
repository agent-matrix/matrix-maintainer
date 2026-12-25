import { useEffect, useMemo, useState } from "react";

import {
  type ActionEvent,
  type RepoState,
  mergeActions,
  mergeRepos,
  parseEvent,
  parseSnapshot,
} from "../lib/statusMerge";

const statusColor = (status: string): string => {
  switch (status) {
    case "success":
    case "healthy":
      return "#16a34a";
    case "running":
    case "degraded":
      return "#f59e0b";
    case "failed":
    case "down":
      return "#dc2626";
    default:
      return "#6b7280";
  }
};

export default function Home() {
  const [repos, setRepos] = useState<RepoState>({});
  const [actions, setActions] = useState<ActionEvent[]>([]);

  useEffect(() => {
    let closed = false;
    let ws: WebSocket | null = null;
    let poll: ReturnType<typeof setInterval> | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let backoff = 1000;
    let inflight: AbortController | null = null;

    // Only the latest snapshot request counts (older ones are aborted), and a
    // snapshot is merged by timestamp, so it can't undo a newer live event.
    const loadStatus = () => {
      inflight?.abort();
      const ctl = new AbortController();
      inflight = ctl;
      fetch("/api/status", { signal: ctl.signal, cache: "no-store" })
        .then((res) => (res.ok ? res.json() : null))
        .then((body) => {
          if (closed || ctl !== inflight) return;
          const snap = parseSnapshot(body);
          if (!snap) return;
          setRepos((prev) => mergeRepos(prev, snap.repos));
          setActions((prev) => mergeActions(prev, snap.actions));
        })
        .catch(() => undefined);
    };

    // Same-origin /ws by default (Next.js proxies it to the backend); an
    // explicit NEXT_PUBLIC_WS_URL still wins, e.g. for local development.
    const wsUrl = (
      process.env.NEXT_PUBLIC_WS_URL ||
      `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws`
    ).trim();

    const connect = () => {
      if (closed) return;
      ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        backoff = 1000;
        if (poll) {
          clearInterval(poll);
          poll = null;
        }
        loadStatus();
      };
      ws.onmessage = (event) => {
        if (closed) return;
        const data = parseEvent(event.data);
        if (!data) return;                      // ignore malformed messages
        const updated = data.updated as number;   // parseEvent requires a finite server time
        setRepos((prev) => mergeRepos(prev, { [data.repo]: { status: data.status, updated } }));
        setActions((prev) => mergeActions(prev, [data]));
      };
      ws.onclose = () => {
        if (closed) return;
        // Live updates unavailable: keep the page fresh by polling, and retry.
        if (!poll) poll = setInterval(loadStatus, 15000);
        retry = setTimeout(connect, backoff);
        backoff = Math.min(backoff * 2, 60000);
      };
    };

    loadStatus();
    connect();

    return () => {
      closed = true;
      inflight?.abort();
      if (poll) clearInterval(poll);
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, []);

  const repoEntries = useMemo(() => Object.entries(repos).sort(([a], [b]) => a.localeCompare(b)), [repos]);

  return (
    <main style={{ fontFamily: "Inter, sans-serif", margin: "2rem auto", maxWidth: 900 }}>
      <h1>Matrix Codex Status</h1>
      <p>Live monitoring for Agent-Matrix repositories.</p>

      <h2>Repositories</h2>
      {repoEntries.map(([name, info]) => (
        <div key={name} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: "9999px", background: statusColor(info.status) }} />
          <strong>{name}</strong>
          <span>{info.status}</span>
        </div>
      ))}

      <h2 style={{ marginTop: 24 }}>Live Actions</h2>
      {actions.map((event, idx) => (
        <div key={`${event.repo}-${idx}`}>[{event.status}] {event.repo}</div>
      ))}
    </main>
  );
}
