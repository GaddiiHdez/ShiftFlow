import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Check,
  Loader2,
  Pencil,
  Plus,
  Search,
  UserCheck,
  UserX,
  WifiOff,
  X,
} from 'lucide-react';
import {
  ApiError,
  apiFetch,
  formatDuration,
  loadReadCache,
  saveReadCache,
} from '@/lib/api';
import { cn } from '@/lib/utils';
import type {
  Area,
  AuthorizedBranch,
  Employee,
  EmployeeListResponse,
  Position,
  Skill,
} from '@/types/api';

const WEEKDAY_LABELS = ['L', 'M', 'Mi', 'J', 'V', 'S', 'D'];

export function EmployeesView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';

  const [employees, setEmployees] = useState<Employee[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [loading, setLoading] = useState(true);
  const [offlineFallback, setOfflineFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [selectedAreaId, setSelectedAreaId] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('active');

  const [sheetOpen, setSheetOpen] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [formCode, setFormCode] = useState('');
  const [formName, setFormName] = useState('');
  const [formPositionId, setFormPositionId] = useState('');
  const [formContractType, setFormContractType] = useState<'TC' | 'TP'>('TC');
  const [formWeeklyMinutes, setFormWeeklyMinutes] = useState(2760);
  const [formWorkdays, setFormWorkdays] = useState(6);
  const [formSkillIds, setFormSkillIds] = useState<string[]>([]);
  const [formEligibleAreaIds, setFormEligibleAreaIds] = useState<string[]>([]);
  const [formWeekdays, setFormWeekdays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const [formActive, setFormActive] = useState(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setOfflineFallback(false);
    try {
      const [empRes, areaRes, posRes, skillRes] = await Promise.all([
        apiFetch<EmployeeListResponse>(
          `/branches/${branch.branch_id}/employees?limit=200`,
        ),
        apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
        apiFetch<Position[]>(`/branches/${branch.branch_id}/positions`),
        apiFetch<Skill[]>(`/branches/${branch.branch_id}/skills`),
      ]);
      setEmployees(empRes.items);
      setAreas(areaRes);
      setPositions(posRes);
      setSkills(skillRes);
      saveReadCache(`employees_${branch.branch_id}`, {
        employees: empRes.items,
        areas: areaRes,
        positions: posRes,
        skills: skillRes,
      });
    } catch {
      const cached = loadReadCache<{
        employees: Employee[];
        areas: Area[];
        positions: Position[];
        skills: Skill[];
      }>(`employees_${branch.branch_id}`);
      if (cached) {
        setEmployees(cached.employees);
        setAreas(cached.areas);
        setPositions(cached.positions);
        setSkills(cached.skills);
        setOfflineFallback(true);
      } else {
        setError('No se pudo cargar la plantilla de colaboradores.');
      }
    } finally {
      setLoading(false);
    }
  }, [branch.branch_id]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  function openCreateSheet() {
    setEditingEmployee(null);
    setFormCode('');
    setFormName('');
    const defaultPos = positions[0];
    setFormPositionId(defaultPos?.id ?? '');
    setFormContractType('TC');
    setFormWeeklyMinutes(2760);
    setFormWorkdays(6);
    setFormSkillIds([]);
    setFormEligibleAreaIds(defaultPos ? [defaultPos.area_id] : []);
    setFormWeekdays([0, 1, 2, 3, 4, 5, 6]);
    setFormActive(true);
    setFormError(null);
    setSheetOpen(true);
  }

  function openEditSheet(emp: Employee) {
    setEditingEmployee(emp);
    setFormCode(emp.employee_code);
    setFormName(emp.display_name);
    setFormPositionId(emp.position_id);
    setFormContractType(emp.contract?.contract_type ?? 'TC');
    setFormWeeklyMinutes(emp.contract?.weekly_minutes ?? 2760);
    setFormWorkdays(emp.contract?.workdays ?? 6);
    setFormSkillIds(emp.skill_ids);
    setFormEligibleAreaIds(emp.eligible_area_ids);
    setFormWeekdays(emp.allowed_weekdays);
    setFormActive(emp.active);
    setFormError(null);
    setSheetOpen(true);
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setFormError(null);
    const payload = {
      display_name: formName.trim(),
      position_id: formPositionId,
      active: formActive,
      contract: {
        contract_type: formContractType,
        weekly_minutes: Number(formWeeklyMinutes),
        workdays: Number(formWorkdays),
        rest_days: Math.max(0, 7 - Number(formWorkdays)),
      },
      skill_ids: formSkillIds,
      eligible_area_ids: formEligibleAreaIds,
      allowed_weekdays: formWeekdays,
    };

    try {
      if (editingEmployee) {
        await apiFetch(
          `/branches/${branch.branch_id}/employees/${editingEmployee.id}`,
          {
            method: 'PATCH',
            body: JSON.stringify(payload),
          },
        );
      } else {
        await apiFetch(`/branches/${branch.branch_id}/employees`, {
          method: 'POST',
          body: JSON.stringify({
            employee_code: formCode.trim().toUpperCase(),
            ...payload,
          }),
        });
      }
      setSheetOpen(false);
      await loadData();
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.detail);
      } else {
        setFormError('No se pudo guardar el colaborador.');
      }
    } finally {
      setSaving(false);
    }
  }

  function toggleItem<T>(list: T[], item: T, setter: (next: T[]) => void) {
    setter(
      list.includes(item) ? list.filter((x) => x !== item) : [...list, item],
    );
  }

  const filtered = employees.filter((emp) => {
    if (statusFilter === 'active' && !emp.active) return false;
    if (statusFilter === 'inactive' && emp.active) return false;
    if (selectedAreaId && emp.primary_area_id !== selectedAreaId) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (
        !emp.display_name.toLowerCase().includes(q) &&
        !emp.employee_code.toLowerCase().includes(q)
      ) {
        return false;
      }
    }
    return true;
  });

  return (
    <div className="space-y-4">
      {offlineFallback && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Modo lectura local: mostrando última plantilla guardada.</span>
        </div>
      )}

      {/* Barra de búsqueda y filtros Mobile-First */}
      <div className="flex flex-col sm:flex-row gap-2.5 sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search
            className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar por código o nombre..."
            aria-label="Buscar colaboradores"
            className="w-full rounded-xl border border-[#E2E8F0] bg-white pl-9 pr-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#4F46E5]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedAreaId}
            onChange={(e) => setSelectedAreaId(e.target.value)}
            aria-label="Filtrar por área"
            className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700"
          >
            <option value="">Todas las áreas</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as 'all' | 'active' | 'inactive')
            }
            aria-label="Filtrar por estado"
            className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700"
          >
            <option value="active">Activos</option>
            <option value="inactive">Inactivos</option>
            <option value="all">Todos</option>
          </select>

          {canEdit && (
            <button
              type="button"
              onClick={openCreateSheet}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>Nuevo</span>
            </button>
          )}
        </div>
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
      ) : filtered.length === 0 ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
          No hay colaboradores que coincidan con los filtros seleccionados.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {filtered.map((emp) => (
            <article
              key={emp.id}
              className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-[#4F46E5]">
                      {emp.employee_code}
                    </span>
                    <span
                      className={cn(
                        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium',
                        emp.active
                          ? 'bg-emerald-50 text-emerald-700'
                          : 'bg-slate-100 text-slate-600',
                      )}
                    >
                      {emp.active ? (
                        <UserCheck className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <UserX className="h-3 w-3" aria-hidden="true" />
                      )}
                      {emp.active ? 'Activo' : 'Inactivo'}
                    </span>
                  </div>
                  <h3 className="mt-1 text-sm font-semibold text-[#0F172A] truncate">
                    {emp.display_name}
                  </h3>
                  <p className="text-xs text-slate-500 truncate">
                    {emp.primary_area_name} · {emp.position_name}
                  </p>
                </div>

                {canEdit && (
                  <button
                    type="button"
                    onClick={() => openEditSheet(emp)}
                    aria-label={`Editar a ${emp.display_name}`}
                    className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-[#0F172A]"
                  >
                    <Pencil className="h-4 w-4" aria-hidden="true" />
                  </button>
                )}
              </div>

              <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                <span>
                  {emp.contract
                    ? `${emp.contract.contract_type} · ${formatDuration(emp.contract.weekly_minutes)} (${emp.contract.workdays}d)`
                    : 'Sin contrato'}
                </span>
                {emp.skill_codes.length > 0 && (
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    {emp.skill_codes.join(', ')}
                  </span>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Bottom-sheet / modal para crear o editar colaborador */}
      {sheetOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-slate-900/40"
          role="dialog"
          aria-modal="true"
          aria-label={
            editingEmployee ? 'Editar colaborador' : 'Nuevo colaborador'
          }
        >
          <div className="w-full md:max-w-lg max-h-[90vh] overflow-y-auto rounded-t-2xl md:rounded-2xl bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
              <h2 className="text-base font-semibold text-[#0F172A]">
                {editingEmployee ? 'Editar colaborador' : 'Nuevo colaborador'}
              </h2>
              <button
                type="button"
                onClick={() => setSheetOpen(false)}
                aria-label="Cerrar formulario"
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleSave} className="mt-4 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Código
                  </label>
                  <input
                    type="text"
                    required
                    disabled={Boolean(editingEmployee)}
                    value={formCode}
                    onChange={(e) => setFormCode(e.target.value)}
                    placeholder="G10"
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm disabled:bg-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Nombre para mostrar
                  </label>
                  <input
                    type="text"
                    required
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    placeholder="Colaborador G10"
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Puesto base
                </label>
                <select
                  value={formPositionId}
                  onChange={(e) => setFormPositionId(e.target.value)}
                  className="w-full rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                >
                  {positions.map((pos) => (
                    <option key={pos.id} value={pos.id}>
                      {pos.name} ({pos.code})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Contrato
                  </label>
                  <select
                    value={formContractType}
                    onChange={(e) => {
                      const next = e.target.value as 'TC' | 'TP';
                      setFormContractType(next);
                      if (next === 'TC') {
                        setFormWeeklyMinutes(2760);
                        setFormWorkdays(6);
                      } else {
                        setFormWeeklyMinutes(1380);
                        setFormWorkdays(3);
                      }
                    }}
                    className="w-full rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2 text-sm"
                  >
                    <option value="TC">TC</option>
                    <option value="TP">TP</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Minutos/sem
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={10080}
                    value={formWeeklyMinutes}
                    onChange={(e) =>
                      setFormWeeklyMinutes(Number(e.target.value))
                    }
                    className="w-full rounded-xl border border-[#E2E8F0] px-2.5 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Días trabajo
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={7}
                    value={formWorkdays}
                    onChange={(e) => setFormWorkdays(Number(e.target.value))}
                    className="w-full rounded-xl border border-[#E2E8F0] px-2.5 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <span className="block text-xs font-medium text-slate-700 mb-1.5">
                  Disponibilidad semanal
                </span>
                <div className="grid grid-cols-7 gap-1.5">
                  {WEEKDAY_LABELS.map((label, idx) => {
                    const active = formWeekdays.includes(idx);
                    return (
                      <button
                        key={label}
                        type="button"
                        onClick={() =>
                          toggleItem(formWeekdays, idx, setFormWeekdays)
                        }
                        className={cn(
                          'py-2 rounded-lg text-xs font-semibold border transition-colors',
                          active
                            ? 'bg-[#4F46E5] border-[#4F46E5] text-white'
                            : 'bg-white border-[#E2E8F0] text-slate-600',
                        )}
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <span className="block text-xs font-medium text-slate-700 mb-1.5">
                  Áreas elegibles
                </span>
                <div className="flex flex-wrap gap-2">
                  {areas.map((area) => {
                    const selected = formEligibleAreaIds.includes(area.id);
                    return (
                      <button
                        key={area.id}
                        type="button"
                        onClick={() =>
                          toggleItem(
                            formEligibleAreaIds,
                            area.id,
                            setFormEligibleAreaIds,
                          )
                        }
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium border',
                          selected
                            ? 'bg-indigo-50 border-[#4F46E5] text-[#4F46E5]'
                            : 'bg-white border-[#E2E8F0] text-slate-600',
                        )}
                      >
                        {selected && <Check className="h-3 w-3" aria-hidden="true" />}
                        {area.name}
                      </button>
                    );
                  })}
                </div>
              </div>

              {skills.length > 0 && (
                <div>
                  <span className="block text-xs font-medium text-slate-700 mb-1.5">
                    Habilidades
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {skills.map((skill) => {
                      const selected = formSkillIds.includes(skill.id);
                      return (
                        <button
                          key={skill.id}
                          type="button"
                          onClick={() =>
                            toggleItem(formSkillIds, skill.id, setFormSkillIds)
                          }
                          className={cn(
                            'inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium border',
                            selected
                              ? 'bg-indigo-50 border-[#4F46E5] text-[#4F46E5]'
                              : 'bg-white border-[#E2E8F0] text-slate-600',
                          )}
                        >
                          {selected && <Check className="h-3 w-3" aria-hidden="true" />}
                          {skill.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={formActive}
                  onChange={(e) => setFormActive(e.target.checked)}
                  className="rounded border-[#E2E8F0]"
                />
                Colaborador activo en plantilla
              </label>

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
                  <span>Guardar</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
