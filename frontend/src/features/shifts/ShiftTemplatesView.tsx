import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Clock,
  Loader2,
  Moon,
  Plus,
  Sun,
  Sunset,
  WifiOff,
  X,
} from 'lucide-react';
import {
  ApiError,
  apiFetch,
  formatDuration,
  formatMinutesAsTime,
  loadReadCache,
  saveReadCache,
} from '@/lib/api';
import { cn } from '@/lib/utils';
import type {
  AuthorizedBranch,
  ShiftClassification,
  ShiftTemplate,
} from '@/types/api';

const CLASSIFICATION_META: Record<
  ShiftClassification,
  { label: string; classes: string; barClass: string; icon: typeof Sun }
> = {
  day: {
    label: 'Diurno',
    classes: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    barClass: 'bg-emerald-500',
    icon: Sun,
  },
  mixed: {
    label: 'Mixto',
    classes: 'bg-amber-50 text-amber-800 border-amber-200',
    barClass: 'bg-amber-500',
    icon: Sunset,
  },
  night: {
    label: 'Nocturno',
    classes: 'bg-violet-50 text-violet-700 border-violet-200',
    barClass: 'bg-violet-600',
    icon: Moon,
  },
};

function timeStringToMinutes(value: string, allowMidnightNextDay: boolean): number {
  const [hStr, mStr] = value.split(':');
  const h = Number(hStr);
  const m = Number(mStr);
  const total = h * 60 + m;
  if (allowMidnightNextDay && total === 0) return 1440;
  return total;
}

export function ShiftTemplatesView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';

  const [templates, setTemplates] = useState<ShiftTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [offlineFallback, setOfflineFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [sheetOpen, setSheetOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [startTime, setStartTime] = useState('08:00');
  const [endTime, setEndTime] = useState('16:00');

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    setOfflineFallback(false);
    try {
      const res = await apiFetch<ShiftTemplate[]>(
        `/branches/${branch.branch_id}/shift-templates`,
      );
      setTemplates(res);
      saveReadCache(`shifts_${branch.branch_id}`, res);
    } catch {
      const cached = loadReadCache<ShiftTemplate[]>(`shifts_${branch.branch_id}`);
      if (cached) {
        setTemplates(cached);
        setOfflineFallback(true);
      } else {
        setError('No se pudo cargar el catálogo de turnos.');
      }
    } finally {
      setLoading(false);
    }
  }, [branch.branch_id]);

  useEffect(() => {
    void loadTemplates();
  }, [loadTemplates]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setFormError(null);
    const startMinute = timeStringToMinutes(startTime, false);
    let endMinute = timeStringToMinutes(endTime, true);
    if (endMinute <= startMinute) {
      endMinute += 1440;
    }

    try {
      await apiFetch(`/branches/${branch.branch_id}/shift-templates`, {
        method: 'POST',
        body: JSON.stringify({
          code: code.trim().toUpperCase(),
          name: name.trim(),
          start_minute: startMinute,
          end_minute: endMinute,
          break_segments: [],
          approved: true,
          active: true,
        }),
      });
      setSheetOpen(false);
      setCode('');
      setName('');
      await loadTemplates();
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.detail);
      } else {
        setFormError('No se pudo crear la plantilla de turno.');
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-4">
      {offlineFallback && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Modo lectura local: mostrando último catálogo guardado.</span>
        </div>
      )}

      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          Clasificación automática por intervalos según política vigente.
        </p>
        {canEdit && (
          <button
            type="button"
            onClick={() => {
              setFormError(null);
              setSheetOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 shrink-0"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Nuevo turno</span>
          </button>
        )}
      </div>

      {loading ? (
        <div className="space-y-2.5">
          <div className="h-20 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
          <div className="h-20 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
        </div>
      ) : error ? (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {error}
        </div>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
          Esta sucursal aún no tiene plantillas de turno registradas.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {templates.map((st) => {
            const meta = CLASSIFICATION_META[st.classification];
            const Icon = meta.icon;
            const leftPct = Math.max(
              0,
              Math.min(100, ((st.start_minute - 360) / 1080) * 100),
            );
            const widthPct = Math.max(
              6,
              Math.min(100 - leftPct, (st.gross_minutes / 1080) * 100),
            );

            return (
              <article
                key={st.id}
                className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-500">
                        {st.code}
                      </span>
                      <span
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium',
                          meta.classes,
                        )}
                      >
                        <Icon className="h-3 w-3" aria-hidden="true" />
                        {meta.label}
                      </span>
                    </div>
                    <h3 className="mt-1 text-sm font-semibold text-[#0F172A]">
                      {formatMinutesAsTime(st.start_minute)} –{' '}
                      {formatMinutesAsTime(st.end_minute)}
                    </h3>
                  </div>

                  <div className="text-right text-xs">
                    <p className="font-semibold text-[#0F172A]">
                      {formatDuration(st.computed_minutes)}
                    </p>
                    <p className="text-slate-500">{st.computed_minutes} min</p>
                  </div>
                </div>

                {/* Banda horaria visual 06:00 - 24:00 */}
                <div className="space-y-1">
                  <div className="h-2 w-full rounded-full bg-slate-100 relative overflow-hidden">
                    <div
                      className={cn('h-full rounded-full absolute', meta.barClass)}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] text-slate-400">
                    <span>06:00</span>
                    <span>
                      Diurno {st.day_minutes}m · Nocturno {st.night_minutes}m
                    </span>
                    <span>24:00</span>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {sheetOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-slate-900/40"
          role="dialog"
          aria-modal="true"
          aria-label="Nueva plantilla de turno"
        >
          <div className="w-full md:max-w-md rounded-t-2xl md:rounded-2xl bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
                <h2 className="text-base font-semibold text-[#0F172A]">
                  Nueva plantilla de turno
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSheetOpen(false)}
                aria-label="Cerrar formulario"
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="mt-4 space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Código
                  </label>
                  <input
                    type="text"
                    required
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    placeholder="T960-1380"
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Nombre
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Cierre 16:00-23:00"
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Hora inicio
                  </label>
                  <input
                    type="time"
                    required
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Hora fin
                  </label>
                  <input
                    type="time"
                    required
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm"
                  />
                </div>
              </div>

              {formError && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {formError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setSheetOpen(false)}
                  className="rounded-xl border border-[#E2E8F0] px-4 py-2.5 text-sm font-medium text-slate-700"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {saving && (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  )}
                  <span>Crear turno</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
