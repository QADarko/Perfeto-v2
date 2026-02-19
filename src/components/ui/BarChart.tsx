import React from 'react';

export interface BarChartItem {
  label: string;
  value: number;
  color?: string;
}

interface BarChartProps {
  items: BarChartItem[];
  title?: string;
  valueLabel?: string;
  maxBars?: number;
  height?: number;
  barColor?: string;
}

export const BarChart: React.FC<BarChartProps> = ({
  items,
  title,
  valueLabel = 'ms',
  maxBars = 12,
  height = 220,
  barColor = 'var(--color-accent-primary)',
}) => {
  const displayItems = items.slice(0, maxBars);
  const safeValues = displayItems.map(i => Math.max(0, Number(i.value) || 0));
  const maxVal = Math.max(...safeValues, 1);
  const barHeight = displayItems.length > 0
    ? Math.max(14, (height - 40 - displayItems.length * 24) / displayItems.length)
    : 14;

  return (
    <div className="bar-chart" style={{ minWidth: 280, maxWidth: 420 }}>
      {title && (
        <div style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', fontWeight: 600, marginBottom: 8 }}>
          {title}
        </div>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {displayItems.map((item, idx) => (
          <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div
              style={{
                flex: '0 0 120px',
                fontSize: 'var(--font-size-tiny)',
                color: 'var(--color-text-muted)',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
              title={item.label}
            >
              {item.label}
            </div>
            <div style={{ flex: 1, height: barHeight, background: 'rgba(255,255,255,0.06)', borderRadius: 4, overflow: 'hidden' }}>
              <div
                style={{
                  width: `${Math.min(100, Math.max(0, (safeValues[idx] ?? 0) / maxVal * 100))}%`,
                  height: '100%',
                  background: item.color || barColor,
                  borderRadius: 4,
                  minWidth: (safeValues[idx] ?? 0) > 0 ? 4 : 0,
                }}
              />
            </div>
            <span style={{ flex: '0 0 48px', fontSize: 'var(--font-size-tiny)', color: 'var(--color-text-muted)', textAlign: 'right' }}>
              {safeValues[idx] ?? 0} {valueLabel}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};
