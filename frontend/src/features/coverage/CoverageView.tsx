import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Layers, Loader2, Plus, Trash2 } from 'lucide-react';
import { ApiError, apiFetch, formatMinutesAsTime } from '@/lib/api';
import type { Area, AuthorizedBranch, CoverageRequirement } from '@/types/api';

const WEEKDAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

export function CoverageView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';
  const [items, setItems] = useState<CoverageRequirement[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [areaId, setAreaId] = useState('');
  const [weekday, setWeekday] = useState<number>(0);
  const [specificDate, setSpecificDate] = useState('');
  const [startMin, setStartMin] = useState(480);
  const [endMin, setEndMin] = useState(1380);
  const [minimum, setMinimum] = useState(1);
  const [desired, setDesired] = useState(1);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [covRes, areaRes] = await Promise.all([
        apiFetch<CoverageRequirement[]>(`/branches/${branch.branch_id}/coverage`),
        apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
      ]);
      setItems(covRes);
      setAreas(areaRes);
      setAreaId((prev) => prev || areaRes[0]?.id || '');
    } catch {
      setError('No se pudo cargar la cobertura.');
    } finally {
      setLoading(false);
    }
  }, [branch.branch_id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch(`/branches/${branch.branch_id}/coverage`, {
        method: 'POST',
        body: JSON.stringify({
          area_id: areaId,
          weekday: specificDate ? null : weekday,
          specific_date: specificDate || null,
          start_minute: Number(startMin),
          end_minute: Number(endMin),
          minimum: Number(minimum),
          desired: Number(desired),
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Error al guardar cobertura.');
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    await apiFetch(`/branches/${branch.branch_id}/coverage/${id}`, { method: 'DELETE' });
    await load();
  }

  const areaMap = Object.fromEntries(areas.map((a) => [a.id, a.name]));

  return (
    <div className="space-y-4 max-w-4xl">
      {canEdit && (
        <form
          onSubmit={handleAdd}
          className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-[#0F172A] flex items-center gap-2">
            <Layers className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
            <span>Agregar necesidad de cobertura o excepción por fecha</span>
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
            <select
              value={areaId}
              onChange={(e) => setAreaId(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              {areas.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <select
              value={weekday}
              disabled={Boolean(specificDate)}
              onChange={(e) => setWeekday(Number(e.target.value))}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2 disabled:bg-slate-100"
            >
              {WEEKDAYS.map((w, i) => (
                <option key={w} value={i}>
                  {w}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={specificDate}
              onChange={(e) => setSpecificDate(e.target.value)}
              aria-label="Fecha excepcional"
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <input
              type="number"
              value={startMin}
              onChange={(e) => setStartMin(Number(e.target.value))}
              placeholder="Inicio (min)"
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <input
              type="number"
              value={endMin}
              onChange={(e) => setEndMin(Number(e.target.value))}
              placeholder="Fin (min)"
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <div className="flex gap-2">
              <input
                type="number"
                min={0}
                value={minimum}
                onChange={(e) => setMinimum(Number(e.target.value))}
                placeholder="Mín"
                className="w-1/2 rounded-xl border border-[#E2E8F0] px-2.5 py-2"
              />
              <input
                type="number"
                min={0}
                value={desired}
                onChange={(e) => setDesired(Number(e.target.value))}
                placeholder="Des"
                className="w-1/2 rounded-xl border border-[#E2E8F0] px-2.5 py-2"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            <span>Agregar franja</span>
          </button>
        </form>
      )}

      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {items.map((c) => (
            <div
              key={c.id}
              className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-sm flex items-center justify-between gap-2 text-xs"
            >
              <div>
                <p className="font-semibold text-[#0F172A]">
                  {areaMap[c.area_id] ?? c.area_id} ·{' '}
                  {c.specific_date ? `Excepción ${c.specific_date}` : WEEKDAYS[c.weekday ?? 0]}
                </p>
                <p className="text-slate-500 mt-0.5">
                  {formatMinutesAsTime(c.start_minute)} – {formatMinutesAsTime(c.end_minute)} · Mín{' '}
                  {c.minimum} / Des {c.desired}
                </p>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleDelete(c.id)}
                  aria-label="Eliminar cobertura"
                  className="p-2 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
