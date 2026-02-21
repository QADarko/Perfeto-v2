import { describe, it, expect } from 'vitest';
import {
  isRunPayloadLoad,
  isRunPayloadSuite,
  isRunPayloadSingle,
  type LoadRunPayload,
  type SuiteRunPayload,
} from './api';

describe('api types', () => {
  it('isRunPayloadLoad identifies load payload', () => {
    const p: LoadRunPayload = {
      type: 'load',
      samples: 100,
      rps: 10,
      p50_ms: 50,
      p95_ms: 100,
      p99_ms: 150,
      failed: 0,
      error_rate_pct: 0,
    };
    expect(isRunPayloadLoad(p)).toBe(true);
    expect(isRunPayloadSuite(p)).toBe(false);
  });

  it('isRunPayloadSuite identifies suite payload', () => {
    const p: SuiteRunPayload = {
      type: 'suite',
      started_at: null,
      finished_at: new Date().toISOString(),
    };
    expect(isRunPayloadSuite(p)).toBe(true);
    expect(isRunPayloadLoad(p)).toBe(false);
  });

  it('isRunPayloadSingle identifies single payload', () => {
    const single = {
      type: 'single' as const,
      url: 'https://x.com',
      ok: true,
      elapsed_ms: 10,
      status: null as number | null,
      error: null as string | null,
      headers: {} as Record<string, string>,
      body_preview: '',
    };
    expect(isRunPayloadSingle(single)).toBe(true);
  });
});
