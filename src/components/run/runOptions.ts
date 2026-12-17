/** Test types and advanced options of the Run tab: how they combine, what is sent, and what a run will do. */
import type { RunMode } from '../../types/api';

export type TestType = 'api' | 'load' | 'security';

const TEST_TYPES: TestType[] = ['api', 'load', 'security'];
export const MAX_VUS = 20;
export const MAX_DURATION_S = 600;

export const modeIncludes = (mode: RunMode, type: TestType) => mode.split('+').includes(type);

/** The mode with one test type added, e.g. "api" + load -> "api+load". */
export function addTestType(mode: RunMode, type: TestType): RunMode {
  return TEST_TYPES.filter(t => t === type || modeIncludes(mode, t)).join('+') as RunMode;
}

export interface AdvancedLoad {
  enabled: boolean;
  stagesMode: boolean;
  stageProfile: string;
  stressMode: boolean;
  stressErrorRate: number;
  stressStepVus: number;
  stressStepDuration: number;
  stressMaxDuration: number;
  slaMonitoring: boolean;
  slaP95Ms: number;
  slaErrorPct: number;
  autoFail: boolean;
  scheduleEnabled: boolean;
  scheduleAt: string;
  scheduleCron: string;
}

export interface AdvancedSecurity {
  enabled: boolean;
  activeScan: boolean;
  injectionDetection: boolean;
  parameterFuzzing: boolean;
  dependencyScan: boolean;
  tlsValidation: boolean;
  /** Also send the extra test requests with POST, PUT, PATCH and DELETE. */
  includeWrites: boolean;
}

export interface RunOptions {
  mode: RunMode;
  vus: number;
  duration: number;
  rampUp: number;
  load: AdvancedLoad;
  security: AdvancedSecurity;
}

export interface Stage {
  duration_s: number;
  vus: number;
}

/** "10s:5, 30s:20" -> stages, or an error message. */
export function parseStages(profile: string): Stage[] | string {
  const stages: Stage[] = [];
  for (const part of profile.split(',').map(p => p.trim()).filter(Boolean)) {
    const match = /^(\d+)\s*s?\s*:\s*(\d+)$/i.exec(part);
    if (!match) return `Stage "${part}" is not valid. Use duration:users, for example 10s:5, 30s:20.`;
    const stage = { duration_s: Number(match[1]), vus: Number(match[2]) };
    if (stage.duration_s < 1 || stage.vus < 1) return `Stage "${part}" needs at least 1 second and 1 user.`;
    if (stage.vus > MAX_VUS) return `Stage "${part}" has more than the maximum of ${MAX_VUS} users.`;
    stages.push(stage);
  }
  if (stages.length === 0) return 'Enter a stage profile, for example 10s:5, 30s:20.';
  if (stages.reduce((sum, s) => sum + s.duration_s, 0) > MAX_DURATION_S) return `The stages together take longer than ${MAX_DURATION_S} seconds.`;
  return stages;
}

/** Local date and time from the input as UTC, or undefined when it is not a date. */
function toUtc(local: string): string | undefined {
  const date = new Date(local);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

/** What must be corrected before the run can start, otherwise null. */
export function findOptionError({ mode, load }: RunOptions, scope: 'collection' | 'single'): string | null {
  if (!load.enabled || !modeIncludes(mode, 'load')) return null;
  if (load.stagesMode && load.stressMode) return 'Choose either stages or stress mode, not both.';
  if (load.stagesMode) {
    const stages = parseStages(load.stageProfile);
    if (typeof stages === 'string') return stages;
  }
  if (load.scheduleEnabled && scope === 'collection') {
    const at = load.scheduleAt.trim();
    const cron = load.scheduleCron.trim();
    if (!at && !cron) return 'Scheduling is on: enter a date or a cron expression.';
    if (at && cron) return 'Enter either a schedule date or a cron expression, not both.';
    if (at && !toUtc(at)) return 'The schedule date is not valid.';
  }
  return null;
}

export const isScheduled = ({ mode, load }: RunOptions, scope: 'collection' | 'single') =>
  scope === 'collection' && load.enabled && load.scheduleEnabled && modeIncludes(mode, 'load');

/** The load, security and scheduling fields of POST /api/run. Only what applies to the mode is included. */
export function buildRunOptions(options: RunOptions, scope: 'collection' | 'single'): Record<string, unknown> {
  const { mode, vus, duration, rampUp, load, security } = options;
  const out: Record<string, unknown> = { mode };
  if (modeIncludes(mode, 'load')) {
    Object.assign(out, { vus, duration, ramp_up_s: rampUp || undefined });
    if (load.enabled) {
      const stages = load.stagesMode ? parseStages(load.stageProfile) : undefined;
      if (Array.isArray(stages)) out.stages = stages;
      if (load.stressMode) {
        Object.assign(out, {
          stress_mode: true,
          stress_error_rate_pct: load.stressErrorRate,
          stress_step_vus: load.stressStepVus,
          stress_step_duration_s: load.stressStepDuration,
          stress_max_duration_s: load.stressMaxDuration,
        });
      }
      if (load.slaMonitoring) {
        Object.assign(out, {
          sla_p95_ms_max: load.slaP95Ms,
          sla_error_pct_max: load.slaErrorPct,
          auto_fail_on_threshold: load.autoFail || undefined,
        });
      }
    }
    if (isScheduled(options, scope)) {
      Object.assign(out, {
        schedule_at: load.scheduleAt.trim() ? toUtc(load.scheduleAt.trim()) : undefined,
        schedule_cron: load.scheduleCron.trim() || undefined,
        schedule_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      });
    }
  }
  if (modeIncludes(mode, 'security') && security.enabled) {
    Object.assign(out, {
      security_active_scan: security.activeScan,
      security_injection_detection: security.injectionDetection,
      security_parameter_fuzzing: security.parameterFuzzing,
      security_dependency_cve_scan: security.dependencyScan,
      security_tls_validation: security.tlsValidation,
      security_include_writes: security.includeWrites,
    });
  }
  return out;
}

export interface PlanLine {
  text: string;
  warning?: boolean;
}

/** What will happen when Run is clicked, in plain words. `method` is null for a collection. */
export function describeRun(options: RunOptions, method: string | null): PlanLine[] {
  const { mode, vus, duration, rampUp, load, security } = options;
  const lines: PlanLine[] = [];
  const what = method ? `the ${method} request` : 'every request in the collection';
  const changesData = method !== null && method !== 'GET';

  if (modeIncludes(mode, 'api')) lines.push({ text: `API test: sends ${what} once and checks the response.` });

  if (modeIncludes(mode, 'security')) {
    lines.push({ text: 'Security test: checks HTTPS, security headers, data leaks and error details in the response.' });
    if (security.enabled) {
      const probes = [
        security.activeScan && 'active scanning',
        security.injectionDetection && 'injection detection',
        security.parameterFuzzing && 'parameter fuzzing',
      ].filter(Boolean);
      const passive = [
        security.tlsValidation && 'TLS certificate',
        security.dependencyScan && 'visible software versions',
      ].filter(Boolean);
      if (passive.length) lines.push({ text: `Also checks: ${passive.join(', ')}.` });
      if (probes.length && security.includeWrites && method !== 'GET') {
        lines.push({
          text: `Sends up to 200 extra ${method ?? 'test'} requests for ${probes.join(', ')}${method ? '' : ', including POST, PUT, PATCH and DELETE'}. They really create, change or delete data, and can lock accounts on login requests.`,
          warning: true,
        });
      } else if (probes.length && changesData) {
        lines.push({ text: `Not performed for ${method}: ${probes.join(', ')}. These send extra test requests, which could change data.`, warning: true });
      } else if (probes.length) {
        lines.push({ text: `Sends extra test requests${method ? '' : ' to the GET requests'} for ${probes.join(', ')}.` });
      }
      if (!probes.length && !passive.length) lines.push({ text: 'Advanced security is on, but no check is selected.', warning: true });
    }
  }

  if (modeIncludes(mode, 'load')) {
    const stages = load.enabled && load.stagesMode ? parseStages(load.stageProfile) : null;
    let how = `with ${vus} user${vus === 1 ? '' : 's'} for ${duration} s${rampUp ? `, ramping up over ${rampUp} s` : ''}`;
    if (Array.isArray(stages)) how = `in ${stages.length} stage${stages.length === 1 ? '' : 's'}: ${stages.map(s => `${s.vus} users for ${s.duration_s} s`).join(', then ')}`;
    else if (load.enabled && load.stressMode) {
      how = `starting with ${vus} users, adding ${load.stressStepVus} every ${load.stressStepDuration} s (up to ${MAX_VUS}), until more than ${load.stressErrorRate}% fail or ${load.stressMaxDuration} s have passed`;
    }
    lines.push({ text: `Load test: sends ${what} over and over, ${how}.` });
    if (changesData) lines.push({ text: `The load test repeats this ${method} many times, so it can create, change or delete data each time.`, warning: true });
    if (!method) lines.push({ text: 'The load test also repeats requests that create, change or delete data.', warning: true });
    if (load.enabled && load.slaMonitoring) {
      lines.push({ text: `SLA: ${load.autoFail ? 'fails' : 'warns'} when P95 is above ${load.slaP95Ms} ms or more than ${load.slaErrorPct}% fail.` });
    }
  }
  return lines;
}
