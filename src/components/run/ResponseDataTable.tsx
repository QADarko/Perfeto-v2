import React, { useState } from 'react';
import { Pagination } from '../ui/Pagination';
import { formatCell, humanizeKey, toFieldTable, toTable, type ResponseTable } from './responseData';

const PAGE_SIZE = 50;
const MAX_NESTING = 4;

/** A field's value: nested objects and lists become tables of their own. */
const FieldValue: React.FC<{ value: unknown; depth: number }> = ({ value, depth }) => {
  const plainList = Array.isArray(value) && value.every(v => typeof v !== 'object' || v === null);
  const nested = typeof value === 'object' && value !== null && !plainList && depth < MAX_NESTING ? toTable(value) : null;
  return nested ? <ResponseDataTable table={nested} depth={depth + 1} /> : <>{formatCell(value)}</>;
};

const FieldsTable: React.FC<{ table: ResponseTable; depth: number }> = ({ table, depth }) => (
  <div className="data-table-wrap" style={depth > 0 ? { maxHeight: 'none' } : undefined}>
    <table className="data-table data-table--fields">
      <tbody>
        {table.rows.map((row, i) => (
          <tr key={i}>
            <td title={String(row.field)}>{humanizeKey(String(row.field))}</td>
            <td><FieldValue value={row.value} depth={depth} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const RecordsTable: React.FC<{ table: ResponseTable; depth: number }> = ({ table, depth }) => {
  const { columns, rows, hiddenColumns, extra } = table;
  const [page, setPage] = useState(0);
  const [openRow, setOpenRow] = useState<number | null>(null);
  const simpleExtra = extra.filter(([, v]) => typeof v !== 'object');
  const nestedExtra = extra.filter(([, v]) => typeof v === 'object');
  // A list of plain values has nothing more to open.
  const expandable = columns.length + hiddenColumns.length > 1 || rows.some(r => typeof r[columns[0]] === 'object');
  const start = page * PAGE_SIZE;
  return (
    <div>
      <p className="response-note">
        {rows.length} record{rows.length === 1 ? '' : 's'}
        {simpleExtra.map(([key, value]) => ` · ${humanizeKey(key)}: ${formatCell(value)}`).join('')}
        {hiddenColumns.length > 0 && (
          <span title={hiddenColumns.map(humanizeKey).join(', ')}>
            {` · ${hiddenColumns.length} empty column${hiddenColumns.length === 1 ? '' : 's'} hidden`}
          </span>
        )}
        {expandable && ' · Click a row to see all its fields'}
      </p>
      <div className="data-table-wrap">
        <table className="data-table data-table--records">
          <thead>
            <tr>{columns.map(c => <th key={c} title={c}>{humanizeKey(c)}</th>)}</tr>
          </thead>
          <tbody>
            {rows.slice(start, start + PAGE_SIZE).map((row, i) => {
              const index = start + i;
              const open = openRow === index;
              const toggle = () => setOpenRow(open ? null : index);
              return (
                <React.Fragment key={index}>
                  <tr className={expandable ? 'data-table__row--clickable' : undefined} onClick={expandable ? toggle : undefined}>
                    {columns.map((c, n) => {
                      const text = formatCell(row[c]);
                      return (
                        <td key={c} title={text.slice(0, 500)}>
                          {n === 0 && expandable ? (
                            <button type="button" className="data-table__toggle" aria-expanded={open}>
                              <span aria-hidden>{open ? '▾' : '▸'}</span> {text}
                            </button>
                          ) : text}
                        </td>
                      );
                    })}
                  </tr>
                  {open && (
                    <tr>
                      <td colSpan={columns.length} className="data-table__details">
                        <FieldsTable table={toFieldTable(row)} depth={depth + 1} />
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <Pagination
        page={page}
        pageSize={PAGE_SIZE}
        total={rows.length}
        onChange={p => { setPage(p); setOpenRow(null); }}
        label="Record pages"
      />
      {nestedExtra.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <p className="response-note">Other data in this response</p>
          <FieldsTable table={toFieldTable(Object.fromEntries(nestedExtra))} depth={depth + 1} />
        </div>
      )}
    </div>
  );
};

export function ResponseDataTable({ table, depth = 0 }: { table: ResponseTable; depth?: number }): React.ReactElement {
  return table.kind === 'fields' ? <FieldsTable table={table} depth={depth} /> : <RecordsTable table={table} depth={depth} />;
}
