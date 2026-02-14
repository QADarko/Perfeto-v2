import React from 'react';

export type RunStatus = 'passed' | 'failed' | 'running' | 'queued' | 'warning';

const labelMap: Record<RunStatus, string> = {
  passed: 'PASSED',
  failed: 'FAILED',
  running: 'RUNNING',
  queued: 'QUEUED',
  warning: 'WARNING',
};

interface StatusPillProps {
  status: RunStatus;
}

export const StatusPill: React.FC<StatusPillProps> = ({ status }) => {
  const classes = ['status-pill', `status-pill--${status}`];
  return <span className={classes.join(' ')}>{labelMap[status]}</span>;
};

