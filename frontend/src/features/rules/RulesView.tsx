import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Loader2, Plus, ShieldAlert, Trash2 } from 'lucide-react';
import { ApiError, apiFetch } from '@/lib/api';
import { cn } from '@/lib/utils';
import type {
  AuthorizedBranch,
  ConstraintRule,
  Employee,
  EmployeeListResponse,
} from '@/types/api';

const WEEKDAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

function describeRule(r: ConstraintRule, empNames: Record<string, string>): string {
  const ids = ((r.parameters.employee_ids as string[] | undefined) ?? []).map(
    (id) => empNames[id] ?? id,
  );
  const wd = typeof r.parameters.weekday === 'number' ? WEEKDAYS[r.parameters.weekday] : '';
  switch (r.rule_type) {
    case 'rest_day':
      return `${ids.join(', ')} descansa obligatoriamente el ${wd}.`;
    case 'required_work':
      return `${ids.join(', ')} debe trabajar el ${wd}.`;
    case 'required_start':
      return `${ids.join(', ')} inicia al minuto ${String(r.parameters.start_minute)} el ${wd}.`;
    case 'required_end':
      return `${ids.join(', ')} termina al minuto ${String(r.parameters.end_minute)} el ${wd}.`;
    case 'allowed_shift_types':
      return `${ids.join(', ')} solo turnos ${String(r.parameters.types)} el ${wd}.`;
    case 'incompatible_pair':
      return `Incompatibilidad ${r.priority === 'hard' ? 'estricta' : 'blanda'} entre ${ids.join(' y ')}.`;
    default:
      return `${r.rule_type}: ${JSON.stringify(r.parameters)}`;
  }
}

export function RulesView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';
  const [rules, setRules] = useState<ConstraintRule[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [ruleType, setRuleType] = useState<'rest_day' | 'incompatible_pair'>('rest_day');
  const [empA, setEmpA] = useState('');
  const [empB, setEmpB] = useState('');
  const [weekday, setWeekday] = useState(0);
  const [priority, setPriority] = useState<'hard' | 'soft'>('hard');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rulesRes, empRes] = await Promise.all([
        apiFetch<ConstraintRule[]>(`/branches/${branch.branch_id}/rules`),
        apiFetch<EmployeeListResponse>(`/branches/${branch.branch_id}/employees?limit=200`),
      ]);
      setRules(rulesRes);
      setEmployees(empRes.items);
      setEmpA((p) => p || empRes.items[0]?.id || '');
      setEmpB((p) => p || empRes.items[1]?.id || empRes.items[0]?.id || '');
    } catch {
      setError('No se pudieron cargar las reglas.');
    } finally {
      setLoading(false);
    }
  }, [branch.branch_id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    const params =
      ruleType === 'rest_day'
        ? { employee_ids: [empA], weekday }
        : { employee_ids: [empA, empB] };
    try {
      await apiFetch(`/branches/${branch.branch_id}/rules`, {
        method: 'POST',
        body: JSON.stringify({
          rule_type: ruleType,
          scope: ruleType === 'incompatible_pair' ? 'pair' : 'employee',
          parameters: params,
          priority,
          weight: 10,
          enabled: true,
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Regla inválida.');
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    await apiFetch(`/branches/${branch.branch_id}/rules/${id}`, { method: 'DELETE' });
    await load();
  }

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e.employee_code]));

  return (
    <div className="space-y-4 max-w-4xl">
      {canEdit && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-[#0F172A] flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
            <span>Nueva regla operativa</span>
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
            <select
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value as 'rest_day' | 'incompatible_pair')}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              <option value="rest_day">Descanso obligatorio</option>
              <option value="incompatible_pair">Par incompatible</option>
            </select>

            <select
              value={empA}
              onChange={(e) => setEmpA(e.target.value)}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.employee_code} - {e.display_name}
                </option>
              ))}
            </select>

            {ruleType === 'rest_day' ? (
              <select
                value={weekday}
                onChange={(e) => setWeekday(Number(e.target.value))}
                className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
              >
                {WEEKDAYS.map((w, i) => (
                  <option key={w} value={i}>
                    {w}
                  </option>
                ))}
              </select>
            ) : (
              <select
                value={empB}
                onChange={(e) => setEmpB(e.target.value)}
                className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
              >
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.employee_code} - {e.display_name}
                  </option>
                ))}
              </select>
            )}

            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value as 'hard' | 'soft')}
              className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2"
            >
              <option value="hard">Obligatoria (Hard)</option>
              <option value="soft">Preferencia (Soft)</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            <span>Guardar regla</span>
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
          {rules.map((r) => (
            <div
              key={r.id}
              className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-sm flex items-center justify-between gap-3 text-xs"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      'rounded-full px-2 py-0.5 text-[10px] font-semibold',
                      r.priority === 'hard'
                        ? 'bg-red-50 text-red-700'
                        : 'bg-amber-50 text-amber-800',
                    )}
                  >
                    {r.priority === 'hard' ? 'Obligatoria' : `Preferencia (${r.weight})`}
                  </span>
                  <span className="font-mono text-slate-500">{r.rule_type}</span>
                </div>
                <p className="mt-1 text-[#0F172A] font-medium">
                  {describeRule(r, empMap)}
                </p>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleDelete(r.id)}
                  aria-label="Eliminar regla"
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
