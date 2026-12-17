import { describe, it, expect } from 'vitest';
import {
  apiErrorMessage,
  buildManualRequest,
  findMissingVariables,
  findVariables,
  getJsonBodyError,
  isSecretVariable,
  splitSavedHeaders,
  withScheme,
  type ManualRequest,
} from './manualRequest';

const request = (over: Partial<ManualRequest> = {}): ManualRequest => ({
  url: 'https://a.test/x',
  method: 'POST',
  headers: [],
  contentType: 'application/json',
  body: '{"a": 1}',
  ...over,
});

describe('buildManualRequest', () => {
  it.each(['POST', 'PUT', 'PATCH', 'DELETE'] as const)('sends the body untouched with its content type for %s', method => {
    expect(buildManualRequest(request({ method, body: ' {"a": 1}\n' }), {})).toEqual({
      url: 'https://a.test/x',
      headers: { 'Content-Type': 'application/json' },
      body: ' {"a": 1}\n',
    });
  });

  it('sends no body for GET or when blank, but keeps headers', () => {
    const headers = [{ key: 'Accept', value: 'application/json' }, { key: '', value: 'ignored' }];
    const expected = { url: 'https://a.test/x', headers: { Accept: 'application/json' } };
    expect(buildManualRequest(request({ method: 'GET', headers }), {})).toEqual(expected);
    expect(buildManualRequest(request({ body: ' \n', headers }), {})).toEqual(expected);
  });

  it('lets an explicit content type header win', () => {
    const headers = [{ key: 'content-type', value: 'application/vnd.api+json' }];
    expect(buildManualRequest(request({ headers }), {}).headers).toEqual({ 'content-type': 'application/vnd.api+json' });
  });

  it('resolves variables in url, headers and body and leaves unknown ones', () => {
    const built = buildManualRequest(
      request({
        url: '{{baseUrl}}/x/{{ id }}',
        headers: [{ key: 'Authorization', value: 'Bearer {{token}}' }],
        body: '{"u": "{{username}}", "c": "{{constructor}}"}',
      }),
      { baseUrl: 'https://a.test', token: '$&t', username: '' }
    );
    expect(built.url).toBe('https://a.test/x/{{ id }}');
    expect(built.headers?.Authorization).toBe('Bearer $&t');
    expect(built.body).toBe('{"u": "{{username}}", "c": "{{constructor}}"}');
  });
});

it('sends the access token as a bearer header unless one was added by hand', () => {
  const get = request({ method: 'GET' });
  expect(buildManualRequest(get, { accessToken: ' abc ' }).headers).toEqual({ Authorization: 'Bearer abc' });
  expect(buildManualRequest(get, { accessToken: 'Bearer abc' }).headers).toEqual({ Authorization: 'Bearer abc' });
  expect(buildManualRequest(get, { accessToken: '' }).headers).toBeUndefined();
  const headers = [{ key: 'authorization', value: 'Basic xyz' }];
  expect(buildManualRequest({ ...get, headers }, { accessToken: 'abc' }).headers).toEqual({ authorization: 'Basic xyz' });
  expect(isSecretVariable('accessToken')).toBe(true);
});

it('leaves out an Authorization header whose variable is empty', () => {
  const r = request({
    method: 'GET',
    url: '{{baseUrl}}/x',
    headers: [{ key: 'Authorization', value: 'Bearer {{token}}' }, { key: 'X-Id', value: '{{id}}' }],
  });
  expect(findMissingVariables(r, {})).toEqual(['baseUrl', 'id']);
  const values = { baseUrl: 'https://a.test', id: '1' };
  expect(buildManualRequest(r, values).headers).toEqual({ 'X-Id': '1' });
  expect(buildManualRequest(r, { ...values, accessToken: 'abc' }).headers?.Authorization).toBe('Bearer abc');
  expect(buildManualRequest(r, { ...values, token: 'xyz', accessToken: 'abc' }).headers?.Authorization).toBe('Bearer xyz');
});

it('withScheme adds a missing scheme only', () => {
  expect(withScheme('api.test/x')).toBe('https://api.test/x');
  expect(withScheme('api.test:8443/x')).toBe('https://api.test:8443/x');
  expect(withScheme('localhost:3000/x')).toBe('http://localhost:3000/x');
  expect(withScheme('localhost.example.com/x')).toBe('https://localhost.example.com/x');
  for (const same of ['http://api.test', 'HTTPS://api.test', '{{baseUrl}}/x', '']) expect(withScheme(same)).toBe(same);
});

it('builds a full url when the variable holds only a host', () => {
  expect(buildManualRequest(request({ url: '{{baseUrl}}/api' }), { baseUrl: 'api.test' }).url).toBe('https://api.test/api');
  expect(buildManualRequest(request({ url: '{{baseUrl}}/api' }), { baseUrl: ' https://api.test/ ' }).url).toBe('https://api.test/api');
  expect(buildManualRequest(request({ url: 'https://a.test/x?next={{path}}' }), { path: '/home/' }).url).toBe('https://a.test/x?next=/home/');
});

it('apiErrorMessage explains validation errors', () => {
  expect(apiErrorMessage('No access', 'Run failed.')).toBe('No access');
  expect(apiErrorMessage([{ loc: ['body', 'url'], msg: 'invalid URL' }], 'Run failed.')).toBe('Run failed. url: invalid URL');
  expect(apiErrorMessage(undefined, 'Run failed.')).toBe('Run failed.');
});

describe('findVariables', () => {
  it('lists each variable once, ignoring a body that is not sent', () => {
    const r = request({ url: '{{baseUrl}}/{{baseUrl}}', headers: [{ key: 'X', value: '{{token}}' }], body: '{{username}}' });
    expect(findVariables(r)).toEqual(['baseUrl', 'token', 'username']);
    expect(findVariables({ ...r, method: 'GET' })).toEqual(['baseUrl', 'token']);
  });
});

describe('splitSavedHeaders', () => {
  it('maps a known content type to the selector and keeps other headers', () => {
    expect(splitSavedHeaders({ 'content-type': 'text/plain', Accept: '*/*' })).toEqual({
      contentType: 'text/plain',
      headers: [{ key: 'Accept', value: '*/*' }],
    });
    expect(splitSavedHeaders({ 'Content-Type': 'application/vnd.api+json' }).headers).toHaveLength(1);
  });
});

it('getJsonBodyError reports malformed JSON only for the JSON type', () => {
  expect(getJsonBodyError('application/json', '{"a": }')).not.toBeNull();
  expect(getJsonBodyError('application/json', '{"a": 1}')).toBeNull();
  expect(getJsonBodyError('application/json', '')).toBeNull();
  expect(getJsonBodyError('text/plain', '{"a": }')).toBeNull();
});

it('isSecretVariable flags credentials', () => {
  expect(['password', 'apiKey', 'access_token'].every(isSecretVariable)).toBe(true);
  expect(isSecretVariable('baseUrl')).toBe(false);
});
