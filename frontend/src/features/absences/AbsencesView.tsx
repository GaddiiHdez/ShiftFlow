import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { ClipboardList, Loader2, Plus, Trash2 } from 'lucide-react';
import { ApiError, apiFetch } from '@/lib/api';
import type {
  AbsenceRecord,
  AuthorizedBranch,
  Employee,
  EmployeeListResponse,
} from '@/types/api';

export function AbsencesView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';
  const [absences, setAbsences] = useState<AbsenceRecord[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [empId, setEmpId] = useState('');
  const [dateFrom, setDateFrom] = useState('2026-11-30');
  const [dateTo, setDateTo] = useState('2026-11-30');
  const [kind, setKind] = useState('approved_absence');
  const [adjMin, setAdjMin] = useState(460);
  const [justMin, setJustMin] = useState(460);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [absRes, empRes] = await Promise.all([
        apiFetch<AbsenceRecord[]>(`/branches/${branch.branch_id}/absences`),
        apiFetch<EmployeeListResponse>(`/branches/${branch.branch_id}/employees?limit=200`),
      ]);
      setAbsences(absRes);
      setEmployees(empRes.items);
      setEmpId((p) => p || empRes.items[0]?.id || '');
    } catch {
      setError('No se pudieron cargar las incidencias.');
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
      await apiFetch(`/branches/${branch.branch_id}/absences`, {
        method: 'POST',
        body: JSON.stringify({
          employee_id: empId,
          date_from: dateFrom,
          date_to: dateTo,
          kind,
          approved: true,
          target_adjustment_minutes: Number(adjMin),
          justified_minutes: Number(justMin),
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Error al registrar incidencia.');
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    await apiFetch(`/branches/${branch.branch_id}/absences/${id}`, { method: 'DELETE' });
    await load();
  }

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e.employee_code]));

  return (
    <div className="space-y-4 max-w-4xl">
      {canEdit && (
        <form
          onSubmit={handleAdd}
          className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-[#0F172A] flex items-center gap-2">
            <ClipboardList className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
            <span>Registrar ausencia, permiso o incapacidad</span>
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <select
              value={empId}
              onChange={(e) => setEmpId(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.employee_code} - {e.display_name}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              <option value="approved_absence">Ausencia aprobada</option>
              <option value="special_leave">Permiso especial</option>
              <option value="leave">Permiso / Incapacidad</option>
              <option value="vacation">Vacaciones</option>
            </select>
            <input
              type="number"
              min={0}
              value={adjMin}
              onChange={(e) => setAdjMin(Number(e.target.value))}
              placeholder="Ajuste objetivo (min)"
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
            <input
              type="number"
              min={0}
              value={justMin}
              onChange={(e) => setJustMin(Number(e.target.value))}
              placeholder="Minutos justificados"
              className="rounded-xl border border-[#E2E8F0] px-2.5 py-2"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            <span>Registrar</span>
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
        <div className="space-y-2">
          {absences.map((ab) => (
            <div
              key={ab.id}
              className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-sm flex items-center justify-between gap-2 text-xs"
            >
              <div>
                <p className="font-semibold text-[#0F172A]">
                  {empMap[ab.employee_id] ?? ab.employee_id} · {ab.date_from} al {ab.date_to}
                </p>
                <p className="text-slate-500 mt-0.5">
                  Tipo: {ab.kind} · Ajuste objetivo: -{ab.target_adjustment_minutes} min · Justificado:{' '}
                  {ab.justified_minutes} min
                </p>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleDelete(ab.id)}
                  aria-label="Eliminar incidencia"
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
