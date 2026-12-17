import { describe, it, expect } from 'vitest';
import { buildCurl } from './RunResponseSection';

describe('buildCurl', () => {
  it('omits headers and body when none were sent', () => {
    expect(buildCurl('GET', 'https://a.test/x')).toBe('curl -X GET "https://a.test/x"');
  });

  it('includes the sent headers and body, escaping single quotes', () => {
    expect(
      buildCurl('POST', 'https://a.test/x', { headers: { 'Content-Type': 'text/plain' }, body: "it's" })
    ).toBe(`curl -X POST "https://a.test/x" -H 'Content-Type: text/plain' --data-raw 'it'\\''s'`);
  });
});
