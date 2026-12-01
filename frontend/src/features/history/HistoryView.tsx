import { useCallback, useEffect, useState } from 'react';
import { Copy, Download, History } from 'lucide-react';
import { apiFetch, downloadExcel } from '@/lib/api';
import type { AuthorizedBranch, Schedule } from '@/types/api';

export function HistoryView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<Schedule[]>(`/branches/${branch.branch_id}/schedules`);
      setSchedules(res);
    } finally {
      setLoading(false);
    }
  }, [branch.branch_id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRestore(id: string) {
    const cloned = await apiFetch<Schedule>(`/schedules/${id}/clone`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    setMessage(`Versión restaurada como borrador v${cloned.version} (${cloned.week_start}).`);
    await load();
  }

  if (loading) {
    return <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />;
  }

  return (
    <div className="space-y-3 max-w-3xl">
      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
          {message}
        </div>
      )}

      {schedules.length === 0 ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
          Aún no existen versiones registradas.
        </div>
      ) : (
        schedules.map((s) => (
          <div
            key={s.id}
            className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm flex flex-wrap items-center justify-between gap-3"
          >
            <div className="flex items-center gap-3">
              <History className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
              <div>
                <p className="text-sm font-semibold text-[#0F172A]">
                  Semana {s.week_start} · v{s.version}
                </p>
                <p className="text-xs text-slate-500">
                  Estado: {s.status} · Revisión {s.revision}
                  {s.published_at ? ` · Publicado ${s.published_at.slice(0, 10)}` : ''}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleRestore(s.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Restaurar borrador</span>
                </button>
              )}
              <button
                type="button"
                onClick={() =>
                  void downloadExcel(
                    `/schedules/${s.id}/export.xlsx`,
                    `shiftflow_${s.week_start}_v${s.version}.xlsx`,
                  )
                }
                className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Excel</span>
              </button>
            </div>
          </div>
        ))
      )}
    </div>
  );
}
