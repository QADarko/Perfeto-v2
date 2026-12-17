import React, { useMemo } from 'react';
import type { ResponseView } from '../../types/api';

export interface ResponseDiffViewProps {
  left: ResponseView;
  right: ResponseView;
  leftLabel?: string;
  rightLabel?: string;
}

type DiffKind = 'unchanged' | 'added' | 'removed' | 'changed';

interface DiffEntry {
  path: string;
  kind: DiffKind;
  leftVal?: unknown;
  rightVal?: unknown;
}

function flattenObj(obj: unknown, prefix = ''): Array<{ path: string; value: unknown }> {
  const out: Array<{ path: string; value: unknown }> = [];
  if (obj === null || obj === undefined) {
    out.push({ path: prefix || '(root)', value: obj });
    return out;
  }
  if (typeof obj !== 'object') {
    out.push({ path: prefix || '(root)', value: obj });
    return out;
  }
  if (Array.isArray(obj)) {
    obj.forEach((item, i) => {
      out.push(...flattenObj(item, prefix ? `${prefix}[${i}]` : `[${i}]`));
    });
    return out;
  }
  for (const [k, v] of Object.entries(obj)) {
    const p = prefix ? `${prefix}.${k}` : k;
    if (v !== null && typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length > 0) {
      out.push(...flattenObj(v, p));
    } else {
      out.push({ path: p, value: v });
    }
  }
  return out;
}

function diff(left: unknown, right: unknown): DiffEntry[] {
  const leftFlat = flattenObj(left);
  const rightFlat = flattenObj(right);
  const leftMap = new Map(leftFlat.map(({ path, value }) => [path, value]));
  const rightMap = new Map(rightFlat.map(({ path, value }) => [path, value]));
  const paths = new Set([...leftMap.keys(), ...rightMap.keys()]);
  const entries: DiffEntry[] = [];
  for (const path of paths) {
    const l = leftMap.get(path);
    const r = rightMap.get(path);
    if (l === undefined && r !== undefined) entries.push({ path, kind: 'added', rightVal: r });
    else if (l !== undefined && r === undefined) entries.push({ path, kind: 'removed', leftVal: l });
    else if (JSON.stringify(l) !== JSON.stringify(r)) entries.push({ path, kind: 'changed', leftVal: l, rightVal: r });
    else entries.push({ path, kind: 'unchanged', leftVal: l, rightVal: r });
  }
  return entries.sort((a, b) => a.path.localeCompare(b.path));
}

const MAX_ROWS = 500;

export const ResponseDiffView: React.FC<ResponseDiffViewProps> = ({
  left,
  right,
  leftLabel = 'Run A',
  rightLabel = 'Run B',
}) => {
  const leftParsed = useMemo(() => {
    try {
      return JSON.parse(left.body || '{}');
    } catch {
      return {};
    }
  }, [left.body]);
  const rightParsed = useMemo(() => {
    try {
      return JSON.parse(right.body || '{}');
    } catch {
      return {};
    }
  }, [right.body]);

  const diffs = useMemo(() => diff(leftParsed, rightParsed), [leftParsed, rightParsed]);
  const changed = diffs.filter(d => d.kind !== 'unchanged');
  const changedCount = changed.length;
  const shown = diffs.length > MAX_ROWS ? changed.slice(0, MAX_ROWS) : diffs;

  return (
    <div className="response-diff-view" style={{ marginTop: 16 }}>
      <h4 style={{ margin: '0 0 8px', fontSize: 'var(--font-size-body)' }}>Compare responses</h4>
      <p style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-small)', margin: '0 0 12px' }}>
        {leftLabel} vs {rightLabel} · {changedCount} difference(s)
        {shown.length < diffs.length && ` · showing ${shown.length === changedCount ? 'only the differences' : `the first ${MAX_ROWS}`}`}
      </p>
      <div style={{ overflow: 'auto', maxHeight: 340, border: '1px solid var(--color-border-card)', borderRadius: 10 }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--color-border-card)', background: 'var(--color-panel-secondary)' }}>
              <th style={{ textAlign: 'left', padding: 8, width: '30%' }}>Path</th>
              <th style={{ textAlign: 'left', padding: 8, width: '35%' }}>{leftLabel}</th>
              <th style={{ textAlign: 'left', padding: 8, width: '35%' }}>{rightLabel}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((d, i) => (
              <tr
                key={i}
                style={{
                  borderBottom: '1px solid var(--color-border-card)',
                  background: d.kind === 'added' ? 'rgba(34, 197, 94, 0.08)' : d.kind === 'removed' ? 'rgba(239, 68, 68, 0.08)' : d.kind === 'changed' ? 'rgba(234, 179, 8, 0.08)' : undefined,
                }}
              >
                <td style={{ padding: 8, fontFamily: 'monospace' }}>{d.path}</td>
                <td style={{ padding: 8, wordBreak: 'break-all' }}>
                  {d.kind === 'removed' || d.kind === 'changed' ? String(d.leftVal) : d.kind === 'added' ? '—' : String(d.leftVal)}
                </td>
                <td style={{ padding: 8, wordBreak: 'break-all' }}>
                  {d.kind === 'added' || d.kind === 'changed' ? String(d.rightVal) : d.kind === 'removed' ? '—' : String(d.rightVal)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
