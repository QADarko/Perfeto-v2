import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { ReportListSection, type ReportSummary } from '../components/reports/ReportListSection';
import { ReportSelectedSection } from '../components/reports/ReportSelectedSection';
import type { FunctionalRunPayload, LoadRunPayload, SecurityRunPayload, SuiteRunPayload, SingleRunPayload } from '../types/api';

type ReportDetails = FunctionalRunPayload | LoadRunPayload | SecurityRunPayload | SuiteRunPayload | SingleRunPayload;

export const ReportsPage: React.FC = () => {
  const { currentWorkspace } = useWorkspace();
  const [searchParams] = useSearchParams();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [selected, setSelected] = useState<ReportSummary | null>(null);
  const [details, setDetails] = useState<ReportDetails | null>(null);
  const [filterType, setFilterType] = useState<string>('all');
  const [error, setError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const selectedIdRef = useRef<string | null>(null);
  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    const load = async () => {
      setLoadingList(true);
      setError(null);
      try {
        const url = `${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url);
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
        setError(e?.message || 'Network error while loading reports.');
      } finally {
        setLoadingList(false);
      }
    };
    load();
  }, [authFetch, workspaceId, searchParams]);

  const filteredReports = useMemo(() => {
    if (filterType === 'all') return reports;
    return reports.filter(r => r.type === filterType);
  }, [reports, filterType]);

  useEffect(() => {
    if (!selected) {
      selectedIdRef.current = null;
      setDetails(null);
      return;
    }
    const reportId = selected.id;
    selectedIdRef.current = reportId;
    setDetails(null);
    setLoadingDetails(true);
    const loadDetails = async () => {
      try {
        const url = `${API_BASE_URL}/api/reports/${reportId}?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url);
        const json = await res.json().catch(() => null);
        if (!res.ok || json == null) return;
        if (selectedIdRef.current === reportId) setDetails(json as ReportDetails);
      } catch {
        // ignore
      } finally {
        if (selectedIdRef.current === reportId) setLoadingDetails(false);
      }
    };
    loadDetails();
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
        onExportJson={exportJson}
        onExportPrint={exportPrint}
      />
    </div>
  );
};
