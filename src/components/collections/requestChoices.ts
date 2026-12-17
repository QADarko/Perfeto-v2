import type { CollectionSummary, RequestSummary } from '../layout/WorkspaceSidebar';

export interface BuilderRequest extends RequestSummary {
  /** Name without the collection and folders. */
  label: string;
  /** The target collection already has this request. */
  alreadyAdded: boolean;
}

export interface BuilderFolder {
  /** Folder path inside the collection; '' for requests directly in the collection. */
  name: string;
  requests: BuilderRequest[];
}

export interface BuilderCollection {
  name: string;
  folders: BuilderFolder[];
}

export interface BuilderFilter {
  search: string;
  method: string;
  /** Only requests in this set, when given. */
  only?: Set<string>;
}

/** Collections, folders and requests to choose from. `target` is the collection that requests are added to, if it exists. */
export function listChoices(collections: CollectionSummary[], target: string | null, filter: BuilderFilter): BuilderCollection[] {
  const existing = new Set(collections.find(c => c.name === target)?.requests.map(r => r.name_path));
  const words = filter.search.toLowerCase().split(/\s+/).filter(Boolean);
  return collections
    .filter(c => c.name !== target)
    .map(c => {
      const folders = new Map<string, BuilderRequest[]>();
      for (const r of c.requests) {
        const text = `${r.name_path} ${r.url}`.toLowerCase();
        if (!words.every(w => text.includes(w))) continue;
        if (filter.method && r.method.toUpperCase() !== filter.method) continue;
        if (filter.only && !filter.only.has(r.name_path)) continue;
        const parts = r.name_path.split('/');
        const folder = parts.slice(1, -1).join(' / ');
        const requests = folders.get(folder) ?? [];
        requests.push({
          ...r,
          label: parts[parts.length - 1],
          alreadyAdded: existing.has(`${target}/${r.copied_from ?? r.name_path}`),
        });
        folders.set(folder, requests);
      }
      return { name: c.name, folders: [...folders].map(([name, requests]) => ({ name, requests })) };
    })
    .filter(c => c.folders.length > 0);
}

export type CheckState = 'none' | 'some' | 'all';

/** Paths of the requests that can be selected. */
export const selectablePaths = (folders: BuilderFolder[]): string[] =>
  folders.flatMap(f => f.requests.filter(r => !r.alreadyAdded).map(r => r.name_path));

export function checkState(paths: string[], selected: Set<string>): CheckState {
  const n = paths.filter(p => selected.has(p)).length;
  return n === 0 ? 'none' : n === paths.length ? 'all' : 'some';
}

/** Select all of the paths, or clear them when all are selected already. */
export function togglePaths(paths: string[], selected: Set<string>): Set<string> {
  const next = new Set(selected);
  const clear = checkState(paths, selected) === 'all';
  for (const p of paths) {
    if (clear) next.delete(p);
    else next.add(p);
  }
  return next;
}

export function nameError(name: string, collections: CollectionSummary[]): string | null {
  const n = name.trim();
  if (!n) return 'Enter a name for the collection.';
  if (n.includes('/')) return 'The name cannot contain a slash (/).';
  const existing = collections.find(c => c.name.toLowerCase() === n.toLowerCase());
  return existing ? `A collection named ${existing.name} already exists. Use "Add existing requests" on it instead.` : null;
}
