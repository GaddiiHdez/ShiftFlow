import { useEffect, useState } from 'react';
import { CheckSquare } from 'lucide-react';
import { apiFetch, formatMinutesAsTime } from '@/lib/api';
import type { Area, AuthorizedBranch, TaskDefinition } from '@/types/api';

export function TasksView({ branch }: { branch: AuthorizedBranch }) {
  const [tasks, setTasks] = useState<TaskDefinition[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      try {
        const [tRes, aRes] = await Promise.all([
          apiFetch<TaskDefinition[]>(`/branches/${branch.branch_id}/tasks`),
          apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
        ]);
        if (active) {
          setTasks(tRes);
          setAreas(aRes);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [branch.branch_id]);

  const areaMap = Object.fromEntries(areas.map((a) => [a.id, a.name]));

  if (loading) {
    return <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />;
  }

  return (
    <div className="space-y-3 max-w-3xl">
      {tasks.length === 0 ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-500">
          No hay actividades configuradas en esta sucursal.
        </div>
      ) : (
        tasks.map((t) => (
          <div
            key={t.id}
            className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm flex items-start justify-between gap-3"
          >
            <div>
              <div className="flex items-center gap-2">
                <CheckSquare className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  {t.name} ({t.code})
                </h2>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Área: {areaMap[t.area_id] ?? t.area_id} · Ventana:{' '}
                {formatMinutesAsTime(t.window_start)}–{formatMinutesAsTime(t.window_end)} ·
                Duración: {t.duration_minutes} min
              </p>
            </div>
            <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-[11px] font-medium text-[#4F46E5]">
              {t.exclusive ? 'Exclusiva' : 'Compartida'}
            </span>
          </div>
        ))
      )}
    </div>
  );
}
