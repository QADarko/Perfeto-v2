import React, { useState, useMemo } from 'react';
import type { ResponseView } from '../../types/api';
import { ResponseDataTable } from './ResponseDataTable';
import { parseBody, toTable, type ParsedBody } from './responseData';

export interface ResponseTabsProps {
  view: ResponseView;
  /** Open on the table when the response can be shown as one. */
  preferTable?: boolean;
}

type TabId = 'table' | 'pretty' | 'raw' | 'headers' | 'cookies' | 'timeline';

/* Theme-aware colors (theme.css) */
const jsonColors = {
  key: 'var(--json-key)',
  str: 'var(--json-str)',
  num: 'var(--json-num)',
  bool: 'var(--json-bool)',
  null: 'var(--json-null)',
  bracket: 'var(--json-null)',
};
const jsonStyles = {
  key: { color: jsonColors.key },
  str: { color: jsonColors.str },
  num: { color: jsonColors.num },
  bool: { color: jsonColors.bool },
  null: { color: jsonColors.null },
  bracket: { color: jsonColors.bracket },
};

function JsonNode({ data, depth = 0 }: { data: unknown; depth?: number }) {
  const [open, setOpen] = useState(depth < 2);
  if (data === null || data === undefined) return <span className="json-null" style={jsonStyles.null}>null</span>;
  if (typeof data === 'boolean') return <span className="json-bool" style={jsonStyles.bool}>{String(data)}</span>;
  if (typeof data === 'number') return <span className="json-num" style={jsonStyles.num}>{data}</span>;
  if (typeof data === 'string') return <span className="json-str" style={jsonStyles.str}>"{data}"</span>;
  if (Array.isArray(data)) {
    return (
      <span>
        <button type="button" onClick={() => setOpen(o => !o)} className="json-toggle" aria-expanded={open} style={{ marginRight: 4, background: 'none', border: 'none', cursor: 'pointer', color: jsonColors.bracket }}>
          {open ? '▼' : '▶'}
        </button>
        <span className="json-bracket" style={jsonStyles.bracket}>[</span>
        {open && (
          <div style={{ paddingLeft: 16 }}>
            {data.map((item, i) => (
              <div key={i}>
                <JsonNode data={item} depth={depth + 1} />
              </div>
            ))}
          </div>
        )}
        {!open && <span className="text-muted" style={{ fontSize: 'inherit' }}> {data.length} item{data.length === 1 ? '' : 's'} </span>}
        <span className="json-bracket" style={jsonStyles.bracket}>]</span>
      </span>
    );
  }
  if (typeof data === 'object') {
    const entries = Object.entries(data);
    return (
      <span>
        <button type="button" onClick={() => setOpen(o => !o)} className="json-toggle" aria-expanded={open} style={{ marginRight: 4, background: 'none', border: 'none', cursor: 'pointer', color: jsonColors.bracket }}>
          {open ? '▼' : '▶'}
        </button>
        <span className="json-bracket" style={jsonStyles.bracket}>{'{'}</span>
        {open && (
          <div style={{ paddingLeft: 16 }}>
            {entries.map(([k, v]) => (
              <div key={k}>
                <span className="json-key" style={jsonStyles.key}>"{k}"</span>: <JsonNode data={v} depth={depth + 1} />
              </div>
            ))}
          </div>
        )}
        {!open && <span className="text-muted" style={{ fontSize: 'inherit' }}> {entries.length} field{entries.length === 1 ? '' : 's'} </span>}
        <span className="json-bracket" style={jsonStyles.bracket}>{'}'}</span>
      </span>
    );
  }
  return null;
}

/** Every token becomes an element, so coloring a long text would freeze the page. */
const MAX_HIGHLIGHT_CHARS = 50_000;

/** Highlights raw JSON string with colored spans (for fallback and Raw tab) */
function highlightRawJson(text: string): React.ReactNode {
  if (!text) return '(empty)';
  if (text.length > MAX_HIGHLIGHT_CHARS) return text;
  const parts: React.ReactNode[] = [];
  let pos = 0;
  while (pos < text.length) {
    const rest = text.slice(pos);
    const keyMatch = rest.match(/^"(?:[^"\\]|\\.)*"(?=\s*:)/);
    const strMatch = !keyMatch && rest.match(/^"(?:[^"\\]|\\.)*"/);
    const numMatch = !keyMatch && !strMatch && rest.match(/^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/);
    const boolNullMatch = !keyMatch && !strMatch && rest.match(/^(true|false|null)\b/);
    const bracketMatch = !keyMatch && !strMatch && rest.match(/^[\[\]{},:\s]+/);
    if (keyMatch) {
      parts.push(<span key={pos} className="json-key" style={jsonStyles.key}>{keyMatch[0]}</span>);
      pos += keyMatch[0].length;
    } else if (strMatch) {
      parts.push(<span key={pos} className="json-str" style={jsonStyles.str}>{strMatch[0]}</span>);
      pos += strMatch[0].length;
    } else if (numMatch) {
      parts.push(<span key={pos} className="json-num" style={jsonStyles.num}>{numMatch[0]}</span>);
      pos += numMatch[0].length;
    } else if (boolNullMatch) {
      const cls = boolNullMatch[1] === 'null' ? 'json-null' : 'json-bool';
      const style = boolNullMatch[1] === 'null' ? jsonStyles.null : jsonStyles.bool;
      parts.push(<span key={pos} className={cls} style={style}>{boolNullMatch[1]}</span>);
      pos += boolNullMatch[1].length;
    } else if (bracketMatch) {
      parts.push(<span key={pos} className="json-bracket" style={jsonStyles.bracket}>{bracketMatch[0]}</span>);
      pos += bracketMatch[0].length;
    } else {
      parts.push(<span key={pos} style={jsonStyles.bracket}>{rest[0]}</span>);
      pos += 1;
    }
  }
  return parts;
}

function PrettyContent({ body, parsed }: { body: string; parsed: ParsedBody | null }) {
  if (parsed !== null) {
    return (
      <pre className="json-pretty" style={{ margin: 0, fontFamily: 'ui-monospace, monospace', fontSize: 12 }}>
        <JsonNode data={parsed.data} />
      </pre>
    );
  }
  return (
    <pre className="json-pretty json-raw-fallback" style={{ margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-all', fontFamily: 'ui-monospace, monospace', fontSize: 12 }}>
      {highlightRawJson(body)}
    </pre>
  );
}

function parseSetCookie(headers: Record<string, string>): Array<{ name: string; value: string; attrs?: string }> {
  const lower: Record<string, string> = {};
  for (const [k, v] of Object.entries(headers)) lower[k.toLowerCase()] = v;
  const setCookie = lower['set-cookie'];
  if (!setCookie) return [];
  return [{ name: 'Set-Cookie', value: setCookie, attrs: undefined }];
}

export const ResponseTabs: React.FC<ResponseTabsProps> = ({ view, preferTable = false }) => {
  const parsed = useMemo(() => parseBody(view.body || ''), [view.body]);
  const table = useMemo(() => (parsed ? toTable(parsed.data) : null), [parsed]);
  const [chosenTab, setActiveTab] = useState<TabId>(preferTable ? 'table' : 'pretty');
  const activeTab = chosenTab === 'table' && !table ? 'pretty' : chosenTab;
  const [headerSearch, setHeaderSearch] = useState('');
  const headersArr = useMemo(() => Object.entries(view.headers), [view.headers]);
  const filteredHeaders = useMemo(
    () => (headerSearch.trim() ? headersArr.filter(([k, v]) => `${k} ${v}`.toLowerCase().includes(headerSearch.trim().toLowerCase())) : headersArr),
    [headersArr, headerSearch]
  );
  const cookies = useMemo(() => parseSetCookie(view.headers), [view.headers]);

  const tabs: { id: TabId; label: string }[] = [
    ...(table ? [{ id: 'table' as const, label: 'Table' }] : []),
    { id: 'pretty', label: 'Pretty' },
    { id: 'raw', label: 'Raw' },
    { id: 'headers', label: 'Headers' },
    { id: 'cookies', label: 'Cookies' },
    { id: 'timeline', label: 'Timeline' },
  ];

  const copyHeaders = () => {
    const text = headersArr.map(([k, v]) => `${k}: ${v}`).join('\n');
    navigator.clipboard.writeText(text);
  };

  return (
    <div className="response-tabs">
      <div role="tablist" style={{ display: 'flex', gap: 4, borderBottom: '1px solid var(--response-border)', marginBottom: 12 }}>
        {tabs.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={activeTab === id}
            onClick={() => setActiveTab(id)}
            style={{
              padding: '8px 14px',
              border: 'none',
              borderBottom: activeTab === id ? '2px solid var(--color-primary)' : '2px solid transparent',
              background: 'none',
              cursor: 'pointer',
              fontSize: 'var(--font-size-small)',
              color: activeTab === id ? 'var(--color-primary)' : 'var(--color-text-muted)',
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel" style={{ minHeight: 120 }}>
        {parsed?.truncated && (activeTab === 'table' || activeTab === 'pretty') && (
          <p className="response-note">
            Perfeto saves only the start of long responses, so this data is not complete and the last record may be missing fields.
          </p>
        )}
        {activeTab === 'table' && table && <ResponseDataTable key={view.body.length} table={table} />}
        {activeTab === 'pretty' && (
          <div className="response-json-view" style={{ maxHeight: 360, overflow: 'auto' }}>
            <PrettyContent body={view.body} parsed={parsed} />
          </div>
        )}
        {activeTab === 'raw' && (
          <div className="response-json-view" style={{ maxHeight: 360, overflow: 'auto' }}>
            <pre className="response-raw-view json-pretty" style={{ margin: 0, maxHeight: 360, overflow: 'auto', whiteSpace: 'pre-wrap', wordBreak: 'break-all', fontSize: 13 }}>
              {/^\s*[{\[]/.test(view.body || '') ? highlightRawJson(view.body || '') : (view.body || '(empty)')}
            </pre>
          </div>
        )}
        {activeTab === 'headers' && (
          <div>
            <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
              <input
                type="search"
                placeholder="Search headers…"
                value={headerSearch}
                onChange={e => setHeaderSearch(e.target.value)}
                style={{ flex: 1, padding: '6px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
              />
              <button type="button" onClick={copyHeaders} style={{ padding: '6px 12px', borderRadius: 8, border: '1px solid var(--color-border-card)', cursor: 'pointer' }}>
                Copy all
              </button>
            </div>
            <div style={{ overflow: 'auto', maxHeight: 320, borderRadius: 10, border: '1px solid var(--response-border)' }}>
              <table className="response-headers-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--response-border)' }}>
                    <th style={{ textAlign: 'left', padding: 10 }}>Name</th>
                    <th style={{ textAlign: 'left', padding: 10 }}>Value</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredHeaders.map(([k, v]) => (
                    <tr key={k} style={{ borderBottom: '1px solid var(--response-border)' }}>
                      <td style={{ padding: 10, fontFamily: 'ui-monospace, monospace' }}>{k}</td>
                      <td style={{ padding: 10, wordBreak: 'break-all' }}>{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        {activeTab === 'cookies' && (
          <div style={{ padding: 12 }}>
            {cookies.length === 0 ? (
              <p style={{ color: 'var(--color-text-muted)', margin: 0 }}>No cookies in response.</p>
            ) : (
              <div style={{ borderRadius: 10, border: '1px solid var(--response-border)', overflow: 'hidden' }}>
                <table className="response-headers-table" style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--response-border)' }}>
                      <th style={{ textAlign: 'left', padding: 10 }}>Name</th>
                      <th style={{ textAlign: 'left', padding: 10 }}>Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cookies.map((c, i) => (
                      <tr key={i} style={{ borderBottom: '1px solid var(--response-border)' }}>
                        <td style={{ padding: 10 }}>{c.name}</td>
                        <td style={{ padding: 10, wordBreak: 'break-all' }}>{c.value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
        {activeTab === 'timeline' && (
          <div style={{ padding: 12 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {view.ttfb_ms != null && (
                <div>
                  <span style={{ color: 'var(--color-text-muted)', fontSize: 12 }}>TTFB</span>
                  <div style={{ fontWeight: 600 }}>{view.ttfb_ms} ms</div>
                </div>
              )}
              <div>
                <span style={{ color: 'var(--color-text-muted)', fontSize: 12 }}>Total</span>
                <div style={{ fontWeight: 600 }}>{view.elapsed_ms} ms</div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
