import { describe, it, expect } from 'vitest';
import { contentTypeLabel, formatCell, humanizeKey, parseBody, statusText, toTable } from './responseData';

describe('parseBody', () => {
  it('parses complete JSON and rejects text that is not JSON', () => {
    expect(parseBody('{"a": 1}')).toEqual({ data: { a: 1 }, truncated: false });
    expect(parseBody('<html>')).toBeNull();
    expect(parseBody('{"a": }')).toBeNull();
    expect(parseBody('')).toBeNull();
  });

  it('keeps the readable part wherever the text was cut off', () => {
    const full = '{"items":[{"id":1,"name":"a, \\"b\\" ]}"},{"id":2,"tags":["x","y"],"ok":true}],"total":2}';
    for (let cut = 1; cut < full.length; cut += 1) {
      expect(parseBody(full.slice(0, cut))?.truncated, full.slice(0, cut)).toBe(true);
    }
    expect(parseBody(full.slice(0, full.indexOf('"tags"')))?.data).toEqual({
      items: [{ id: 1, name: 'a, "b" ]}' }, { id: 2 }],
    });
  });
});

describe('toTable', () => {
  it('finds a nested list, hides empty columns and keeps the other fields', () => {
    const rows = [{ id: 1, note: ' ', x: null }, { id: 2, on: false }];
    const expected = { kind: 'records', columns: ['id', 'on'], rows, hiddenColumns: ['note', 'x'], extra: [['total', 2]] };
    expect(toTable({ total: 2, none: null, items: rows })).toEqual(expected);
    expect(toTable({ total: 2, data: { items: rows } })).toEqual(expected);
    expect(toTable(rows)).toEqual({ ...expected, extra: [] });
  });

  it('shows a single object by field, keeping empty ones', () => {
    expect(toTable({ code: 5, info: { a: 1 }, none: null })).toMatchObject({
      kind: 'fields',
      rows: [{ field: 'code', value: 5 }, { field: 'info', value: { a: 1 } }, { field: 'none', value: null }],
    });
  });

  it('shows plain and mixed lists and single values', () => {
    expect(toTable([1, 'b', { c: 1 }])).toMatchObject({ columns: ['value'], rows: [{ value: 1 }, { value: 'b' }, { value: { c: 1 } }] });
    expect(toTable(false)).toMatchObject({ rows: [{ value: false }] });
    expect(toTable([{ a: null }])).toMatchObject({ columns: ['a'], hiddenColumns: [] });
  });

  it('returns null when there is nothing to show', () => {
    for (const data of [null, undefined, [], {}, [{}]]) expect(toTable(data)).toBeNull();
  });
});

it('formats cells, keys and statuses', () => {
  expect([null, '', false, 0, { a: 1 }].map(formatCell)).toEqual(['—', '—', 'No', '0', 'A: 1']);
  expect([['a', 2], [{ a: 1 }], {}, { a: null, bC: { d: 1 } }].map(formatCell)).toEqual(['a, 2', '1 item', '—', 'B c: …']);
  expect([humanizeKey('plateNumber'), humanizeKey('asset_id')]).toEqual(['Plate number', 'Asset id']);
  expect([contentTypeLabel('application/json; charset=utf-8'), contentTypeLabel(undefined)]).toEqual(['JSON', '—']);
  expect([statusText(200), statusText(418), statusText(null)]).toEqual(['200 OK', '418', 'No response']);
});
