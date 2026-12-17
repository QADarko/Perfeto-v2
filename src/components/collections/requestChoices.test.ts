import { expect, test } from 'vitest';
import { checkState, listChoices, nameError, selectablePaths, togglePaths } from './requestChoices';

const req = (name_path: string, method = 'GET', copied_from?: string) => ({ name_path, method, url: `https://x.test/${method}`, copied_from });
const collections = [
  { name: 'Assets', requests: [req('Assets/List'), req('Assets/Admin/Types/Create', 'POST'), req('Assets/Admin/Types/Get')] },
  { name: 'Default', requests: [req('Login', 'POST')] },
  { name: 'Smoke', requests: [req('Smoke/Assets/List', 'GET', 'Assets/List')] },
];
const all = { search: '', method: '' };

test('requests are grouped by collection and folder', () => {
  const [assets, ungrouped, smoke] = listChoices(collections, null, all);
  expect(assets.folders.map(f => [f.name, f.requests.map(r => r.label)])).toEqual([['', ['List']], ['Admin / Types', ['Create', 'Get']]]);
  expect(ungrouped.folders[0].requests[0].label).toBe('Login');
  expect(smoke.name).toBe('Smoke');
});

test('adding to a collection leaves out the collection itself and marks what it already has', () => {
  const choices = listChoices(collections, 'Smoke', all);
  expect(choices.map(c => c.name)).toEqual(['Assets', 'Default']);
  expect(choices[0].folders[0].requests[0].alreadyAdded).toBe(true);
  expect(selectablePaths(choices[0].folders)).toEqual(['Assets/Admin/Types/Create', 'Assets/Admin/Types/Get']);
});

test('filters combine', () => {
  expect(selectablePaths(listChoices(collections, null, { search: 'admin create', method: '' }).flatMap(c => c.folders))).toEqual(['Assets/Admin/Types/Create']);
  expect(selectablePaths(listChoices(collections, null, { search: '', method: 'POST' }).flatMap(c => c.folders))).toEqual(['Assets/Admin/Types/Create', 'Login']);
  expect(listChoices(collections, null, { ...all, only: new Set(['Login']) }).map(c => c.name)).toEqual(['Default']);
  expect(listChoices(collections, null, { search: 'nothing', method: '' })).toEqual([]);
});

test('a group checkbox selects everything, then clears it', () => {
  const some = togglePaths(['a'], new Set(['z']));
  expect(checkState(['a', 'b'], some)).toBe('some');
  const both = togglePaths(['a', 'b'], some);
  expect(checkState(['a', 'b'], both)).toBe('all');
  expect([...togglePaths(['a', 'b'], both)]).toEqual(['z']);
});

test('names are checked before saving', () => {
  expect(nameError('  ', collections)).toBeTruthy();
  expect(nameError('a/b', collections)).toBeTruthy();
  expect(nameError('smoke', collections)).toContain('Smoke already exists');
  expect(nameError('Regression', collections)).toBeNull();
});
