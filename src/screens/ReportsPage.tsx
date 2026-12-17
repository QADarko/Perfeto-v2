import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch, useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { REPORT_TYPES, ReportListSection, type ReportSummary } from '../components/reports/ReportListSection';
import { ReportSelectedSection } from '../components/reports/ReportSelectedSection';
import { ALL_TYPES, filterReports, findPreviousReport, pickReport } from '../utils/reportSelection';
import type { RunPayload } from '../types/api';

type ReportList = { workspaceId: string; reports: ReportSummary[]; error: string | null };
type ReportDetails = { key: string; payload: RunPayload | null; error: string | null };

export const ReportsPage: React.FC = () => {
  const { currentWorkspace } = useWorkspace();
  const { isAuthenticated } = useAuth();
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const workspaceId = currentWorkspace?.id ?? 'default';

  // The type and the selected report are kept in the address, so refreshing or sharing the page shows the same report.
  const [searchParams, setSearchParams] = useSearchParams();
  const typeParam = searchParams.get('type') ?? ALL_TYPES;
  const filterType = REPORT_TYPES.includes(typeParam) ? typeParam : ALL_TYPES;
  const wantedId = searchParams.get('selected');

  const [list, setList] = useState<ReportList | null>(null);
  const [refreshCount, setRefreshCount] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [details, setDetails] = useState<ReportDetails | null>(null);
  const [retryCount, setRetryCount] = useState(0);
  const [correlationUrl, setCorrelationUrl] = useState<string | null>(null);

  // Data of another workspace or report is never shown, not even for a moment.
  const currentList = list?.workspaceId === workspaceId ? list : null;
  const reports = useMemo(() => currentList?.reports ?? [], [currentList]);
  const visibleReports = useMemo(() => filterReports(reports, filterType), [reports, filterType]);
  const selected = useMemo(() => pickReport(reports, filterType, wantedId), [reports, filterType, wantedId]);
  const previousReport = useMemo(() => findPreviousReport(reports, selected), [reports, selected]);
  const selectedId = selected?.id ?? null;
  const detailsKey = `${workspaceId}/${selectedId}`;
  const currentDetails = details?.key === detailsKey ? details : null;

  const show = useCallback((type: string, reportId: string | null) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (type === ALL_TYPES) next.delete('type');
      else next.set('type', type);
      if (reportId) next.set('selected', reportId);
      else next.delete('selected');
      return next;
    }, { replace: true });
  }, [setSearchParams]);

  // A report belongs to one workspace: switching to another one starts at its newest report.
  const previousWorkspace = useRef<string | null>(null);
  useEffect(() => {
    if (!currentWorkspace) return;
    if (previousWorkspace.current && previousWorkspace.current !== currentWorkspace.id) show(filterType, null);
    previousWorkspace.current = currentWorkspace.id;
  }, [currentWorkspace, filterType, show]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const ac = new AbortController();
    const load = async () => {
      setRefreshing(true);
      let error: string | null = null;
      let loaded: ReportSummary[] | null = null;
      try {
        const res = await authFetch(`${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`, { signal: ac.signal });
        const json = await res.json().catch(() => null);
        if (res.ok && Array.isArray(json)) loaded = json;
        else error = typeof json?.detail === 'string' ? json.detail : 'Unable to load reports.';
      } catch {
        error = 'Could not reach the server to load reports.';
      }
      if (ac.signal.aborted) return;
      setList(prev => ({
        workspaceId,
        reports: loaded ?? (prev?.workspaceId === workspaceId ? prev.reports : []),
        error,
      }));
      setRefreshing(false);
    };
    load();
    return () => ac.abort();
  }, [isAuthenticated, authFetch, workspaceId, refreshCount]);

  useEffect(() => {
    if (!selectedId) return;
    const key = `${workspaceId}/${selectedId}`;
    const url = `${API_BASE_URL}/api/reports/${encodeURIComponent(selectedId)}`;
    const workspace = `workspace_id=${encodeURIComponent(workspaceId)}`;
    const ac = new AbortController();
    setDetails(null);
    setCorrelationUrl(null);

    const loadDetails = async () => {
      let error: string | null = null;
      let payload: RunPayload | null = null;
      try {
        const res = await authFetch(`${url}?${workspace}`, { signal: ac.signal });
        const json = await res.json().catch(() => null);
        if (res.ok && json) payload = json as RunPayload;
        else error = typeof json?.detail === 'string' ? json.detail : 'Unable to load this report.';
      } catch {
        error = 'Could not reach the server to load this report.';
      }
      if (!ac.signal.aborted) setDetails({ key, payload, error });
    };
    // Only adds an optional link, so the report is shown without waiting for it.
    const loadCorrelationLink = async () => {
      try {
        const res = await authFetch(`${url}/summary?${workspace}`, { signal: ac.signal });
        const json = await res.json();
        if (res.ok && !ac.signal.aborted) setCorrelationUrl(json?.correlation_dashboard_url ?? null);
      } catch {
        // the link stays hidden
      }
    };
    loadDetails();
    loadCorrelationLink();
    return () => ac.abort();
  }, [selectedId, authFetch, workspaceId, retryCount]);

  const exportJson = () => {
    if (!selected || !currentDetails?.payload) return;
    const blob = new Blob([JSON.stringify(currentDetails.payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selected.filename.replace(/\.json$/i, '')}_export.json`;
    a.click();
    URL.revokeObjectURL(url);
    addToast('Report exported', 'success');
  };

  const isMissing = Boolean(
    wantedId && currentWorkspace && currentList && !currentList.error && !refreshing && !reports.some(r => r.id === wantedId),
  );

  return (
    <div className="app-main__content">
      <ReportListSection
        filterType={filterType}
        onFilterChange={type => show(type, pickReport(reports, type, selectedId)?.id ?? null)}
        reports={visibleReports}
        selected={selected}
        onSelect={report => show(filterType, report.id)}
        error={currentList?.error ?? null}
        notice={isMissing ? 'The report in this link was not found in this workspace.' : null}
        loading={!currentList}
        refreshing={refreshing}
        onRefresh={() => setRefreshCount(n => n + 1)}
      />
      {selected && (
        <ReportSelectedSection
          selected={selected}
          details={currentDetails?.payload ?? null}
          error={currentDetails?.error ?? null}
          onRetry={() => setRetryCount(n => n + 1)}
          correlationUrl={correlationUrl}
          onExportJson={exportJson}
          onExportPrint={() => window.print()}
          previousReport={previousReport}
          onSelectPrevious={report => show(filterType, report.id)}
        />
      )}
    </div>
  );
};
