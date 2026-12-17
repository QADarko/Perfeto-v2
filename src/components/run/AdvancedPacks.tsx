import React, { useId, useState } from 'react';
import { MAX_DURATION_S, MAX_VUS, type AdvancedLoad, type AdvancedSecurity } from './runOptions';

/** Collapsible settings group, closed by default. Shows "On" so enabled settings are not hidden while closed. */
const AdvancedPack: React.FC<{
  title: string;
  description: string;
  enabled: boolean;
  children: React.ReactNode;
}> = ({ title, description, enabled, children }) => {
  const [open, setOpen] = useState(false);
  const contentId = useId();
  return (
    <div className="advanced-pack">
      <button
        type="button"
        className="advanced-pack__toggle"
        aria-expanded={open}
        aria-controls={contentId}
        onClick={() => setOpen(o => !o)}
      >
        <span className="advanced-pack__arrow" aria-hidden>▸</span>
        <span className="advanced-pack__text">
          <span className="advanced-pack__title">{title}</span>
          <span className="advanced-pack__description">{description}</span>
        </span>
        {enabled && <span className="badge-pill">On</span>}
      </button>
      <div id={contentId} className="advanced-pack__content" hidden={!open}>
        {children}
      </div>
    </div>
  );
};

const Hint: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)', display: 'block' }}>{children}</span>
);

const Check: React.FC<{
  label: string;
  hint?: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}> = ({ label, hint, checked, disabled, onChange }) => (
  <label style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
    <input type="checkbox" checked={checked} disabled={disabled} onChange={e => onChange(e.target.checked)} />
    <span>
      {label}
      {hint && <Hint>{hint}</Hint>}
    </span>
  </label>
);

const NumberField: React.FC<{
  label: string;
  value: number;
  min: number;
  max?: number;
  step?: number;
  disabled: boolean;
  onChange: (value: number) => void;
}> = ({ label, value, min, max = Infinity, step, disabled, onChange }) => (
  <label className="field">
    <span className="field-label">{label}</span>
    <input
      className="field-input"
      type="number"
      value={value}
      min={min}
      max={Number.isFinite(max) ? max : undefined}
      step={step}
      disabled={disabled}
      onChange={e => onChange(Math.min(max, Math.max(min, Number(e.target.value) || min)))}
    />
  </label>
);

export const AdvancedLoadPack: React.FC<{
  value: AdvancedLoad;
  onChange: (value: AdvancedLoad) => void;
  /** Manual requests cannot be scheduled: their headers and body can hold tokens, which are never stored. */
  canSchedule: boolean;
}> = ({ value, onChange, canSchedule }) => {
  const set = (patch: Partial<AdvancedLoad>) => onChange({ ...value, ...patch });
  const off = !value.enabled;
  const noStress = off || !value.stressMode;
  const noSchedule = off || !canSchedule || !value.scheduleEnabled;
  return (
    <AdvancedPack title="Advanced load pack" description="Stages, stress mode, SLA limits and scheduling." enabled={value.enabled}>
      <Check label="Enable advanced load" hint="Adds the load test to this run." checked={value.enabled} onChange={enabled => set({ enabled })} />
      <Check
        label="Spike / stages mode"
        checked={value.stagesMode}
        disabled={off}
        onChange={stagesMode => set({ stagesMode, stressMode: stagesMode ? false : value.stressMode })}
      />
      <Check
        label="Stress mode"
        checked={value.stressMode}
        disabled={off}
        onChange={stressMode => set({ stressMode, stagesMode: stressMode ? false : value.stagesMode })}
      />
      <label className="field" style={{ gridColumn: '1 / -1' }}>
        <span className="field-label">Stage profile</span>
        <input
          className="field-input"
          type="text"
          placeholder="10s:5, 30s:20, 10s:5"
          value={value.stageProfile}
          onChange={e => set({ stageProfile: e.target.value })}
          disabled={off || !value.stagesMode}
        />
        <Hint>Format: duration:users, up to {MAX_VUS} users and {MAX_DURATION_S} seconds in total. Replaces VUs and Duration.</Hint>
      </label>
      <NumberField label="Stress error % max" value={value.stressErrorRate} min={0} max={100} step={0.1} disabled={noStress} onChange={stressErrorRate => set({ stressErrorRate })} />
      <NumberField label="Stress step VUs" value={value.stressStepVus} min={1} max={MAX_VUS} disabled={noStress} onChange={stressStepVus => set({ stressStepVus })} />
      <NumberField label="Stress step duration (s)" value={value.stressStepDuration} min={1} max={MAX_DURATION_S} disabled={noStress} onChange={stressStepDuration => set({ stressStepDuration })} />
      <NumberField label="Stress max duration (s)" value={value.stressMaxDuration} min={1} max={MAX_DURATION_S} disabled={noStress} onChange={stressMaxDuration => set({ stressMaxDuration })} />
      <Check
        label="SLA monitoring"
        hint="Warns when a limit is exceeded."
        checked={value.slaMonitoring}
        disabled={off}
        onChange={slaMonitoring => set({ slaMonitoring, autoFail: slaMonitoring && value.autoFail })}
      />
      <Check
        label="Auto-fail on SLA breach"
        checked={value.autoFail}
        disabled={off}
        onChange={autoFail => set({ autoFail, slaMonitoring: autoFail || value.slaMonitoring })}
      />
      <NumberField label="SLA P95 max (ms)" value={value.slaP95Ms} min={1} disabled={off || !value.slaMonitoring} onChange={slaP95Ms => set({ slaP95Ms })} />
      <NumberField label="SLA error % max" value={value.slaErrorPct} min={0} max={100} step={0.1} disabled={off || !value.slaMonitoring} onChange={slaErrorPct => set({ slaErrorPct })} />
      <Check
        label="Run on a schedule"
        hint={canSchedule ? 'Saves the run under Schedules instead of starting it now.' : 'Only for collections, so that tokens and passwords are not stored.'}
        checked={canSchedule && value.scheduleEnabled}
        disabled={off || !canSchedule}
        onChange={scheduleEnabled => set({ scheduleEnabled })}
      />
      <label className="field">
        <span className="field-label">Schedule at</span>
        <input className="field-input" type="datetime-local" value={value.scheduleAt} onChange={e => set({ scheduleAt: e.target.value })} disabled={noSchedule} />
        <Hint>Your local time.</Hint>
      </label>
      <label className="field">
        <span className="field-label">Schedule cron</span>
        <input className="field-input" type="text" placeholder="0 9 * * 1-5" value={value.scheduleCron} onChange={e => set({ scheduleCron: e.target.value })} disabled={noSchedule} />
        <Hint>Repeats, in your local time zone.</Hint>
      </label>
      <label className="field">
        <span className="field-label">Load nodes</span>
        <input className="field-input" type="number" value={1} disabled readOnly />
        <Hint>All load comes from this server. Spreading it over more servers is not available yet.</Hint>
      </label>
    </AdvancedPack>
  );
};

export const AdvancedSecurityPack: React.FC<{
  value: AdvancedSecurity;
  onChange: (value: AdvancedSecurity) => void;
}> = ({ value, onChange }) => {
  const check = (key: Exclude<keyof AdvancedSecurity, 'enabled'>, label: string, hint: string) => (
    <Check label={label} hint={hint} checked={value[key]} disabled={!value.enabled} onChange={checked => onChange({ ...value, [key]: checked })} />
  );
  return (
    <AdvancedPack
      title="Advanced security pack"
      description="Active scanning, injection detection, fuzzing, software versions and TLS."
      enabled={value.enabled}
    >
      <Check
        label="Enable advanced security"
        hint="Adds the security test to this run."
        checked={value.enabled}
        onChange={enabled => onChange({ ...value, enabled })}
      />
      {check('activeScan', 'Active scanning', 'Tries without sign-in, from an unknown website, and with TRACE.')}
      {check('injectionDetection', 'Injection detection', 'Adds quotes and markup to parameters, ids and body fields.')}
      {check('parameterFuzzing', 'Parameter fuzzing', 'Sends empty, negative, special and very long values.')}
      {check('dependencyScan', 'Visible software versions', 'Lists versions the API reveals. Does not look up CVEs.')}
      {check('tlsValidation', 'TLS certificate validation', 'Checks that the certificate is valid and when it expires.')}
      <div className="advanced-pack__risk">
        {check(
          'includeWrites',
          'Also test POST, PUT, PATCH and DELETE',
          'Off: active scanning, injection and fuzzing use GET requests only. On: every test request really runs and can create, change or delete data. Use a test environment.',
        )}
      </div>
    </AdvancedPack>
  );
};
