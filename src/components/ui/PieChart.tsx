import React from 'react';

interface PieChartProps {
  passed: number;
  failed: number;
  size?: number;
  label?: string;
}

export const PieChart: React.FC<PieChartProps> = ({ passed, failed, size = 180, label = 'Result' }) => {
  const total = Math.max(passed + failed, 1);
  const passedPct = Math.round((100 * passed) / total);
  const failedPct = 100 - passedPct;
  const r = size / 2 - 8;
  const cx = size / 2;
  const cy = size / 2;

  const polar = (deg: number) => {
    const rad = (deg - 90) * (Math.PI / 180);
    return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
  };

  const passedDeg = 360 * (passed / total);
  const start = polar(0);
  const end = polar(passedDeg);
  const large = passedDeg > 180 ? 1 : 0;
  const passedPath = passedDeg >= 360
    ? `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx - 0.01} ${cy - r}`
    : passedDeg <= 0
      ? ''
      : `M ${cx} ${cy} L ${start.x} ${start.y} A ${r} ${r} 0 ${large} 1 ${end.x} ${end.y} Z`;
  const failedPath = failedPct <= 0
    ? ''
    : `M ${cx} ${cy} L ${end.x} ${end.y} A ${r} ${r} 0 ${passedDeg > 180 ? 1 : 0} 1 ${start.x} ${start.y} Z`;

  return (
    <div className="pie-chart" style={{ display: 'inline-flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ overflow: 'visible' }}>
        {passedPath && (
          <path
            d={passedPath}
            fill="var(--status-passed)"
            stroke="var(--color-panel)"
            strokeWidth={2}
          />
        )}
        {failedPath && (
          <path
            d={failedPath}
            fill="var(--status-failed)"
            stroke="var(--color-panel)"
            strokeWidth={2}
          />
        )}
      </svg>
      <div style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', fontWeight: 600 }}>
        {label}
      </div>
      <div style={{ display: 'flex', gap: 12, fontSize: 'var(--font-size-small)' }}>
        <span style={{ color: 'var(--status-passed)' }}>Passed {passedPct}%</span>
        <span style={{ color: 'var(--status-failed)' }}>Failed {failedPct}%</span>
      </div>
    </div>
  );
};
