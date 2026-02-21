import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams, useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch, useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { ReportListSection, type ReportSummary } from '../components/reports/ReportListSection';
import { ReportSelectedSection } from '../components/reports/ReportSelectedSection';
import type { FunctionalRunPayload, LoadRunPayload, SecurityRunPayload, SuiteRunPayload, SingleRunPayload } from '../types/api';

type ReportDetails = FunctionalRunPayload | LoadRunPayload | SecurityRunPayload | SuiteRunPayload | SingleRunPayload;

export const ReportsPage: React.FC = () => {
  const { currentWorkspace } = useWorkspace();
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [selected, setSelected] = useState<ReportSummary | null>(null);
  const [details, setDetails] = useState<ReportDetails | null>(null);
  const [summaryMeta, setSummaryMeta] = useState<{ correlation_dashboard_url?: string | null; time_window_ts?: { from_ts: number; to_ts: number } | null } | null>(null);
  const [filterType, setFilterType] = useState<string>('all');
  const [error, setError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const selectedIdRef = useRef<string | null>(null);
  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    if (!isAuthenticated || location.pathname !== '/reports') return;
    const ac = new AbortController();
    const load = async () => {
      setLoadingList(true);
      setError(null);
      try {
        const url = `${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url, { signal: ac.signal });
        if (ac.signal.aborted) return;
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          setError((json.detail as string) || 'Unable to load reports.');
          return;
        }
        const list = Array.isArray(json) ? json : [];
        setReports(list);
        const preferredId = searchParams.get('selected');
        const preferred = list.find((r: ReportSummary) => r.id === preferredId);
        setSelected(preferred ?? list[0] ?? null);
      } catch (e: any) {
        if (ac.signal.aborted || e?.name === 'AbortError') return;
        setError(e?.message || 'Network error while loading reports.');
      } finally {
        if (!ac.signal.aborted) setLoadingList(false);
      }
    };
    load();
    return () => ac.abort();
  }, [isAuthenticated, location.pathname, authFetch, workspaceId, searchParams]);

  const filteredReports = useMemo(() => {
    if (filterType === 'all') return reports;
    return reports.filter(r => r.type === filterType);
  }, [reports, filterType]);

  const previousReport = useMemo(() => {
    if (!selected) return null;
    const idx = reports.findIndex(r => r.id === selected.id);
    if (idx === -1) return null;
    const targetCollection = selected.primary_collection ?? null;
    for (let i = idx + 1; i < reports.length; i += 1) {
      const candidate = reports[i];
      if (candidate.type !== selected.type) continue;
      if ((candidate.primary_collection ?? null) !== targetCollection) continue;
      return candidate;
    }
    return null;
  }, [reports, selected]);

  useEffect(() => {
    if (!selected) {
      selectedIdRef.current = null;
      setDetails(null);
      setSummaryMeta(null);
      return;
    }
    const reportId = selected.id;
    selectedIdRef.current = reportId;
    setDetails(null);
    setLoadingDetails(true);
    const ac = new AbortController();
    const baseUrl = window.location.origin;
    const loadDetails = async () => {
      try {
        const [detailsRes, summaryRes] = await Promise.all([
          authFetch(`${API_BASE_URL}/api/reports/${reportId}?workspace_id=${encodeURIComponent(workspaceId)}`, { signal: ac.signal }),
          authFetch(`${API_BASE_URL}/api/reports/${reportId}/summary?workspace_id=${encodeURIComponent(workspaceId)}&base_url=${encodeURIComponent(baseUrl)}`, { signal: ac.signal }),
        ]);
        if (ac.signal.aborted) return;
        const json = await detailsRes.json().catch(() => null);
        if (!detailsRes.ok || json == null) return;
        if (selectedIdRef.current === reportId) setDetails(json as ReportDetails);
        const summaryJson = await summaryRes.json().catch(() => null);
        if (selectedIdRef.current === reportId && summaryJson && summaryRes.ok) {
          setSummaryMeta({
            correlation_dashboard_url: summaryJson.correlation_dashboard_url ?? null,
            time_window_ts: summaryJson.time_window_ts ?? null,
          });
        } else if (selectedIdRef.current === reportId) {
          setSummaryMeta(null);
        }
      } catch {
        // ignore (incl. AbortError)
      } finally {
        if (selectedIdRef.current === reportId && !ac.signal.aborted) setLoadingDetails(false);
      }
    };
    loadDetails();
    return () => ac.abort();
  }, [selected, authFetch, workspaceId]);

  const exportJson = () => {
    if (!selected || !details) return;
    const blob = new Blob([JSON.stringify(details, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selected.filename.replace(/\.json$/i, '')}_export.json`;
    a.click();
    URL.revokeObjectURL(url);
    addToast('Report exported', 'success');
  };

  const exportPrint = () => {
    window.print();
  };

  return (
    <div className="app-main__content">
      <ReportListSection
        filterType={filterType}
        onFilterChange={setFilterType}
        reports={filteredReports}
        selected={selected}
        onSelect={setSelected}
        error={error}
        loading={loadingList}
      />
      <ReportSelectedSection
        selected={selected}
        details={details}
        loading={loadingDetails}
        summaryMeta={summaryMeta}
        onExportJson={exportJson}
        onExportPrint={exportPrint}
        previousReport={previousReport}
        onSelectPrevious={setSelected}
      />
    </div>
  );
};
