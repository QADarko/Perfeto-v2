import { describe, expect, it } from 'vitest';
import { addTestType, buildRunOptions, describeRun, findOptionError, parseStages, type RunOptions } from './runOptions';

const options = (over: Partial<RunOptions> = {}, load = {}, security = {}): RunOptions => ({
  mode: 'api+load+security',
  vus: 5,
  duration: 10,
  rampUp: 0,
  ...over,
  load: {
    enabled: true, stagesMode: false, stageProfile: '10s:5, 30s:20', stressMode: false, stressErrorRate: 2, stressStepVus: 5,
    stressStepDuration: 10, stressMaxDuration: 60, slaMonitoring: false, slaP95Ms: 200, slaErrorPct: 1, autoFail: false,
    scheduleEnabled: false, scheduleAt: '', scheduleCron: '', ...load,
  },
  security: {
    enabled: true, activeScan: false, injectionDetection: false, parameterFuzzing: false, dependencyScan: false, tlsValidation: false,
    includeWrites: false,
    ...security,
  },
});

it('adds a test type in the order the backend expects', () => {
  expect(addTestType('api', 'security')).toBe('api+security');
  expect(addTestType('api+security', 'load')).toBe('api+load+security');
  expect(addTestType('load', 'load')).toBe('load');
});

it('parses stages and explains what is wrong', () => {
  expect(parseStages('10s:5, 30 : 20')).toEqual([{ duration_s: 10, vus: 5 }, { duration_s: 30, vus: 20 }]);
  expect(parseStages('10s:5, oops')).toContain('"oops"');
  expect(parseStages('10s:50')).toContain('maximum of 20');
  expect(parseStages('400s:1, 400s:1')).toContain('600 seconds');
  expect(parseStages('')).toContain('Enter a stage profile');
});

describe('buildRunOptions', () => {
  it('sends every selected option', () => {
    const body = buildRunOptions(
      options({}, { stressMode: true, slaMonitoring: true, autoFail: true }, { activeScan: true, tlsValidation: true }),
      'single',
    );
    expect(body).toMatchObject({
      mode: 'api+load+security', vus: 5, duration: 10, stress_mode: true, stress_step_vus: 5, stress_max_duration_s: 60,
      sla_p95_ms_max: 200, auto_fail_on_threshold: true, security_active_scan: true, security_tls_validation: true,
      security_parameter_fuzzing: false,
    });
    expect(buildRunOptions(options({}, { stagesMode: true }), 'single').stages).toHaveLength(2);
  });

  it('leaves out what does not belong to the mode or is switched off', () => {
    expect(buildRunOptions(options({ mode: 'api' }, { stressMode: true }, { activeScan: true }), 'single')).toEqual({ mode: 'api' });
    expect(buildRunOptions(options({}, { enabled: false, stressMode: true }), 'single')).not.toHaveProperty('stress_mode');
  });

  it('schedules collections only', () => {
    const scheduled = options({}, { scheduleEnabled: true, scheduleCron: '0 9 * * *' });
    expect(buildRunOptions(scheduled, 'collection')).toMatchObject({ schedule_cron: '0 9 * * *', schedule_timezone: expect.any(String) });
    expect(buildRunOptions(scheduled, 'single')).not.toHaveProperty('schedule_cron');
  });
});

it('finds conflicting or incomplete options', () => {
  expect(findOptionError(options({}, { stagesMode: true, stressMode: true }), 'single')).toContain('not both');
  expect(findOptionError(options({}, { stagesMode: true, stageProfile: 'x' }), 'single')).toContain('"x"');
  expect(findOptionError(options({}, { scheduleEnabled: true }), 'collection')).toContain('enter a date');
  expect(findOptionError(options({}, { scheduleEnabled: true }), 'single')).toBeNull();
  expect(findOptionError(options({ mode: 'api' }, { stagesMode: true, stageProfile: 'x' }), 'single')).toBeNull();
});

it('describes the run, with warnings for requests that change data', () => {
  const text = (o: RunOptions, method: string | null) => describeRun(o, method).map(l => (l.warning ? '! ' : '') + l.text).join('\n');
  expect(text(options({ mode: 'api' }), 'POST').split('\n')).toHaveLength(1);
  const get = text(options({}, {}, { injectionDetection: true }), 'GET');
  expect(get).toContain('5 users for 10 s');
  expect(get).toContain('extra test requests for injection detection');
  expect(get).not.toContain('!');
  const del = text(options({}, {}, { injectionDetection: true }), 'DELETE');
  expect(del).toContain('! Not performed for DELETE: injection detection');
  expect(del).toContain('! The load test repeats this DELETE');
  const writes = { injectionDetection: true, includeWrites: true };
  expect(text(options({}, {}, writes), 'POST')).toContain('! Sends up to 200 extra POST requests for injection detection.');
  expect(text(options({}, {}, writes), null)).toContain('! Sends up to 200 extra test requests for injection detection, including POST');
  expect(text(options({}, {}, writes), 'GET')).not.toContain('!');
  expect(buildRunOptions(options({}, {}, writes), 'single')).toMatchObject({ security_include_writes: true });
  expect(text(options(), 'GET')).toContain('! Advanced security is on, but no check is selected.');
});
