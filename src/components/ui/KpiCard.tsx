import React from 'react';
import { Card } from './Card';

interface KpiCardProps {
  label: string;
  value: React.ReactNode;
  meta?: string;
}

export const KpiCard: React.FC<KpiCardProps> = ({ label, value, meta }) => (
  <Card>
    <div className="kpi-card__label">{label}</div>
    <div className="kpi-card__value">{value}</div>
    {meta && <div className="kpi-card__meta">{meta}</div>}
  </Card>
);

