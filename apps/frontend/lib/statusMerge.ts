// Merging status snapshots (/api/status) and live events (/ws) so that older
// data never overwrites newer: a snapshot that was requested before a live
// event arrived, but answered after it, must not roll the page back.

export type RepoInfo = { status: string; updated: number };
export type RepoState = Record<string, RepoInfo>;
export type ActionEvent = { repo: string; status: string; updated?: number };

const MAX_ACTIONS = 50;

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;
// Server timestamps only: finite numbers (JSON's 1e309 parses as Infinity,
// which would otherwise outrank every later update).
const isTime = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** A live event, or null when the message isn't a well-formed event.
 *  Events without a valid server timestamp are dropped: the browser's clock
 *  must not outrank newer server state. */
export function parseEvent(raw: unknown): ActionEvent | null {
  let data: unknown = raw;
  if (typeof raw === "string") {
    try {
      data = JSON.parse(raw);
    } catch {
      return null;
    }
  }
  if (!isObj(data) || typeof data.repo !== "string" || typeof data.status !== "string") return null;
  if (!isTime(data.updated)) return null;
  return { repo: data.repo, status: data.status, updated: data.updated };
}

/** A status snapshot, or null when the body isn't one. */
export function parseSnapshot(raw: unknown): { repos: RepoState; actions: ActionEvent[] } | null {
  if (!isObj(raw)) return null;
  const repos: RepoState = {};
  if (isObj(raw.repos)) {
    for (const [name, info] of Object.entries(raw.repos)) {
      if (isObj(info) && typeof info.status === "string" && isTime(info.updated)) {
        repos[name] = { status: info.status, updated: info.updated };
      }
    }
  }
  const actions = Array.isArray(raw.actions)
    ? raw.actions.map(parseEvent).filter((e): e is ActionEvent => e !== null)
    : [];
  return { repos, actions };
}

/** Keep, per repository, whichever entry was updated last. */
export function mergeRepos(current: RepoState, incoming: RepoState): RepoState {
  const out: RepoState = { ...current };
  for (const [name, info] of Object.entries(incoming)) {
    const have = out[name];
    if (!have || info.updated >= have.updated) out[name] = info;
  }
  return out;
}

/** Newest first, without duplicates, at most MAX_ACTIONS. */
export function mergeActions(current: ActionEvent[], incoming: ActionEvent[]): ActionEvent[] {
  const seen = new Set<string>();
  const all = [...incoming, ...current].filter((e) => {
    const key = `${e.repo}|${e.status}|${e.updated ?? ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  all.sort((a, b) => (b.updated ?? 0) - (a.updated ?? 0));
  return all.slice(0, MAX_ACTIONS);
}
