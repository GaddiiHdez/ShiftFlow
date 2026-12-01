import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  Copy,
  Download,
  Loader2,
  Lock,
  Play,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Unlock,
  X,
} from 'lucide-react';
import {
  ApiError,
  apiFetch,
  downloadExcel,
  formatDuration,
  formatMinutesAsTime,
} from '@/lib/api';
import { cn } from '@/lib/utils';
import type {
  Area,
  AssignmentStatus,
  AuthorizedBranch,
  DiagnosticItem,
  Employee,
  EmployeeListResponse,
  GenerationJob,
  Schedule,
  ScheduleAssignmentItem,
  ShiftTemplate,
  TaskDefinition,
  ValidationResponse,
} from '@/types/api';

const DAY_LABELS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];

function addDaysIso(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + days));
  return dt.toISOString().slice(0, 10);
}

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  draft: { label: 'Borrador', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  published: {
    label: 'Publicado',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  superseded: {
    label: 'Sustituido',
    cls: 'bg-slate-100 text-slate-600 border-slate-200',
  },
};

export function PlannerView({ branch }: { branch: AuthorizedBranch }) {
  const canEdit = branch.role === 'admin' || branch.role === 'manager';

  const [weekStart, setWeekStart] = useState('2026-11-30');
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [selectedScheduleId, setSelectedScheduleId] = useState('');
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [templates, setTemplates] = useState<ShiftTemplate[]>([]);
  const [tasks, setTasks] = useState<TaskDefinition[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<'day' | 'week'>('day');
  const [activeDayIdx, setActiveDayIdx] = useState(0);

  const [validation, setValidation] = useState<ValidationResponse | null>(null);
  const [activeJob, setActiveJob] = useState<GenerationJob | null>(null);
  const [solverMessage, setSolverMessage] = useState<string | null>(null);
  const [solverDiagnostics, setSolverDiagnostics] = useState<DiagnosticItem[]>([]);

  // Bottom-sheet de edición de celda
  const [editTarget, setEditTarget] = useState<{
    employee: Employee;
    workDate: string;
    current?: ScheduleAssignmentItem;
  } | null>(null);
  const [editStatus, setEditStatus] = useState<AssignmentStatus>('WORK');
  const [editTemplateId, setEditTemplateId] = useState('');
  const [editAreaId, setEditAreaId] = useState('');
  const [editLocked, setEditLocked] = useState(false);
  const [savingCell, setSavingCell] = useState(false);
  const [cellError, setCellError] = useState<string | null>(null);

  // Confirmación de publicación
  const [publishConfirmOpen, setPublishConfirmOpen] = useState(false);
  const [publishing, setPublishing] = useState(false);

  const weekDates = useMemo(
    () => Array.from({ length: 7 }, (_, i) => addDaysIso(weekStart, i)),
    [weekStart],
  );

  const loadSeqRef = useRef(0);

  const loadContext = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setError(null);
    setSchedules([]);
    try {
      const [schedRes, empRes, areaRes, tplRes, taskRes] = await Promise.all([
        apiFetch<Schedule[]>(
          `/branches/${branch.branch_id}/schedules?week_start=${weekStart}`,
        ),
        apiFetch<EmployeeListResponse>(
          `/branches/${branch.branch_id}/employees?limit=200&active=true`,
        ),
        apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
        apiFetch<ShiftTemplate[]>(
          `/branches/${branch.branch_id}/shift-templates`,
        ),
        apiFetch<TaskDefinition[]>(`/branches/${branch.branch_id}/tasks`),
      ]);
      if (seq !== loadSeqRef.current) return;
      setSchedules(schedRes);
      setEmployees(empRes.items);
      setAreas(areaRes);
      setTemplates(tplRes.filter((t) => t.active && t.approved));
      setTasks(taskRes);
      setSelectedScheduleId((prev) =>
        schedRes.some((s) => s.id === prev) ? prev : (schedRes[0]?.id ?? ''),
      );
      setValidation(null);
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setError(
        err instanceof ApiError
          ? err.detail
          : 'No se pudo cargar el planificador de la sucursal.',
      );
    } finally {
      if (seq === loadSeqRef.current) {
        setLoading(false);
      }
    }
  }, [branch.branch_id, weekStart]);

  useEffect(() => {
    void loadContext();
  }, [loadContext]);

  const currentSchedule = useMemo(
    () => schedules.find((s) => s.id === selectedScheduleId) ?? schedules[0] ?? null,
    [schedules, selectedScheduleId],
  );

  const areasById = useMemo(
    () => Object.fromEntries(areas.map((a) => [a.id, a])),
    [areas],
  );
  const tasksById = useMemo(
    () => Object.fromEntries(tasks.map((t) => [t.id, t])),
    [tasks],
  );

  const assignmentMap = useMemo(() => {
    const map = new Map<string, ScheduleAssignmentItem>();
    if (currentSchedule) {
      for (const a of currentSchedule.assignments) {
        map.set(`${a.employee_id}_${a.work_date}`, a);
      }
    }
    return map;
  }, [currentSchedule]);

  // Polling de job en ejecución
  useEffect(() => {
    if (
      !activeJob ||
      (activeJob.status !== 'pending' && activeJob.status !== 'running')
    ) {
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const updated = await apiFetch<GenerationJob>(`/jobs/${activeJob.id}`);
        setActiveJob(updated);
        if (updated.status === 'completed') {
          const st = String(updated.solver_metrics.solver_status ?? 'FEASIBLE');
          setSolverMessage(
            st === 'OPTIMAL'
              ? 'Horario generado en estado óptimo y validado.'
              : `Horario generado (${st}: solución factible válida, no necesariamente óptima).`,
          );
          setSolverDiagnostics([]);
          await loadContext();
        } else if (
          updated.status === 'failed' ||
          updated.status === 'cancelled' ||
          updated.status === 'candidate_unapplied'
        ) {
          setSolverDiagnostics(updated.diagnostics);
          setSolverMessage(
            updated.status === 'cancelled'
              ? 'Generación cancelada; se conserva el borrador previo.'
              : updated.status === 'candidate_unapplied'
                ? 'El borrador cambió mientras se generaba; el resultado quedó guardado como candidato sin sobrescribir cambios.'
                : 'No fue posible generar un horario válido; se conservó el borrador anterior.',
          );
        }
      } catch {
        // reintento en siguiente ciclo si falla lectura puntual
      }
    }, 800);
    return () => window.clearTimeout(timer);
  }, [activeJob, loadContext]);

  async function handleCreateDraft() {
    setError(null);
    loadSeqRef.current += 1;
    try {
      const created = await apiFetch<Schedule>(
        `/branches/${branch.branch_id}/schedules`,
        {
          method: 'POST',
          body: JSON.stringify({ week_start: weekStart }),
        },
      );
      setSchedules((prev) => [created, ...prev]);
      setSelectedScheduleId(created.id);
      setSolverMessage('Borrador creado. Ahora puedes generar o editar turnos.');
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Error al crear borrador.');
    }
  }

  async function handleGenerate(mode: 'full' | 'partial') {
    if (!currentSchedule) return;
    setSolverMessage(null);
    setSolverDiagnostics([]);
    try {
      const job = await apiFetch<GenerationJob>(
        `/schedules/${currentSchedule.id}/generate`,
        {
          method: 'POST',
          body: JSON.stringify({
            mode,
            expected_revision: currentSchedule.revision,
            time_limit_seconds: 30,
            auto_process: true,
          }),
        },
      );
      setActiveJob(job);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'No se pudo iniciar la generación.');
    }
  }

  async function handleCancelJob() {
    if (!activeJob) return;
    try {
      const cancelled = await apiFetch<GenerationJob>(
        `/jobs/${activeJob.id}/cancel`,
        { method: 'POST' },
      );
      setActiveJob(cancelled);
    } catch {
      // ignorar si ya terminó
    }
  }

  async function handleValidate() {
    if (!currentSchedule) return;
    setError(null);
    try {
      const res = await apiFetch<ValidationResponse>(
        `/schedules/${currentSchedule.id}/validate`,
        { method: 'POST' },
      );
      setValidation(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Error al validar el horario.');
    }
  }

  async function handlePublish() {
    if (!currentSchedule) return;
    setPublishing(true);
    setError(null);
    try {
      await apiFetch<Schedule>(`/schedules/${currentSchedule.id}/publish`, {
        method: 'POST',
        body: JSON.stringify({ expected_revision: currentSchedule.revision }),
      });
      setPublishConfirmOpen(false);
      await loadContext();
      setSolverMessage('Horario publicado correctamente e inmutable.');
    } catch (err) {
      setPublishConfirmOpen(false);
      await handleValidate();
      setError(
        err instanceof ApiError
          ? err.detail
          : 'El horario tiene conflictos y no puede publicarse.',
      );
    } finally {
      setPublishing(false);
    }
  }

  async function handleClone() {
    if (!currentSchedule) return;
    setError(null);
    try {
      const cloned = await apiFetch<Schedule>(
        `/schedules/${currentSchedule.id}/clone`,
        { method: 'POST', body: JSON.stringify({}) },
      );
      await loadContext();
      setSelectedScheduleId(cloned.id);
      setSolverMessage(`Clonado como borrador v${cloned.version}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'No se pudo clonar el horario.');
    }
  }

  async function handleExportExcel() {
    if (!currentSchedule) return;
    try {
      await downloadExcel(
        `/schedules/${currentSchedule.id}/export.xlsx`,
        `shiftflow_${weekStart}_v${currentSchedule.version}.xlsx`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'No se pudo exportar Excel.');
    }
  }

  function openCellEditor(emp: Employee, workDate: string) {
    if (!canEdit || !currentSchedule || currentSchedule.status !== 'draft') return;
    const current = assignmentMap.get(`${emp.id}_${workDate}`);
    setEditTarget({ employee: emp, workDate, current });
    setEditStatus(current?.status ?? 'WORK');
    setEditTemplateId(current?.shift_template_id ?? templates[0]?.id ?? '');
    setEditAreaId(current?.effective_area_id ?? emp.primary_area_id);
    setEditLocked(current?.locked ?? false);
    setCellError(null);
  }

  async function handleSaveCell(event: FormEvent) {
    event.preventDefault();
    if (!currentSchedule || !editTarget) return;
    setSavingCell(true);
    setCellError(null);
    const tpl = templates.find((t) => t.id === editTemplateId);
    try {
      const res = await apiFetch<{
        assignment: ScheduleAssignmentItem;
        validation: ValidationResponse;
      }>(`/schedules/${currentSchedule.id}/assignments`, {
        method: 'PUT',
        body: JSON.stringify({
          expected_revision: currentSchedule.revision,
          employee_id: editTarget.employee.id,
          work_date: editTarget.workDate,
          status: editStatus,
          shift_template_id: editStatus === 'WORK' ? (tpl?.id ?? null) : null,
          effective_area_id: editStatus === 'WORK' ? editAreaId : null,
          start_minute: editStatus === 'WORK' ? (tpl?.start_minute ?? 480) : null,
          end_minute: editStatus === 'WORK' ? (tpl?.end_minute ?? 960) : null,
          breaks: editStatus === 'WORK' ? (tpl?.break_segments ?? []) : [],
          locked: editLocked,
        }),
      });
      setValidation(res.validation);
      setEditTarget(null);
      await loadContext();
      setValidation(res.validation);
    } catch (err) {
      setCellError(
        err instanceof ApiError
          ? err.detail
          : 'No se pudo guardar la asignación.',
      );
    } finally {
      setSavingCell(false);
    }
  }

  const jobRunning =
    activeJob?.status === 'pending' || activeJob?.status === 'running';

  return (
    <div className="space-y-4">
      {/* Cabecera de control de semana y versión */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex items-center gap-2 flex-wrap">
            <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
              <CalendarDays className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
              <span>Semana:</span>
              <input
                type="date"
                value={weekStart}
                onChange={(e) => setWeekStart(e.target.value)}
                className="rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs font-medium"
              />
            </label>

            {schedules.length > 0 && (
              <select
                aria-label="Versión de horario"
                value={currentSchedule?.id ?? ''}
                onChange={(e) => setSelectedScheduleId(e.target.value)}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium"
              >
                {schedules.map((s) => (
                  <option key={s.id} value={s.id}>
                    v{s.version} · {STATUS_BADGE[s.status]?.label ?? s.status} (rev{' '}
                    {s.revision})
                  </option>
                ))}
              </select>
            )}

            {currentSchedule && (
              <span
                className={cn(
                  'inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold',
                  STATUS_BADGE[currentSchedule.status]?.cls,
                )}
              >
                {STATUS_BADGE[currentSchedule.status]?.label}
              </span>
            )}
          </div>

          <div className="flex items-center gap-1 rounded-lg border border-[#E2E8F0] p-0.5 bg-[#F8FAFC]">
            <button
              type="button"
              onClick={() => setViewMode('day')}
              className={cn(
                'px-2.5 py-1 rounded-md text-xs font-medium',
                viewMode === 'day'
                  ? 'bg-white text-[#4F46E5] shadow-sm'
                  : 'text-slate-600',
              )}
            >
              Día
            </button>
            <button
              type="button"
              onClick={() => setViewMode('week')}
              className={cn(
                'px-2.5 py-1 rounded-md text-xs font-medium',
                viewMode === 'week'
                  ? 'bg-white text-[#4F46E5] shadow-sm'
                  : 'text-slate-600',
              )}
            >
              Semana
            </button>
          </div>
        </div>

        {/* Botonera de acciones operativas */}
        <div className="flex flex-wrap gap-2">
          {canEdit && !loading && !currentSchedule && (
            <button
              type="button"
              onClick={() => void handleCreateDraft()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Crear borrador semanal</span>
            </button>
          )}

          {canEdit && currentSchedule?.status === 'draft' && (
            <>
              <button
                type="button"
                disabled={jobRunning}
                onClick={() => void handleGenerate('full')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#4F46E5] px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Generar</span>
              </button>
              <button
                type="button"
                disabled={jobRunning}
                onClick={() => void handleGenerate('partial')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Regenerar parcial</span>
              </button>
              <button
                type="button"
                onClick={() => void handleValidate()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Validar</span>
              </button>
              <button
                type="button"
                onClick={() => setPublishConfirmOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Publicar</span>
              </button>
            </>
          )}

          {canEdit && currentSchedule && (
            <button
              type="button"
              onClick={() => void handleClone()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Clonar</span>
            </button>
          )}

          {currentSchedule && (
            <button
              type="button"
              onClick={() => void handleExportExcel()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Excel</span>
            </button>
          )}
        </div>
      </div>

      {/* Estado de job en curso */}
      {jobRunning && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-900">
          <div className="flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin text-[#4F46E5]" aria-hidden="true" />
            <span>
              Ejecutando motor CP-SAT ({activeJob?.mode === 'partial' ? 'parcial' : 'completo'})...
            </span>
          </div>
          <button
            type="button"
            onClick={() => void handleCancelJob()}
            className="rounded-lg border border-indigo-300 bg-white px-2.5 py-1 font-medium text-indigo-700"
          >
            Cancelar
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      {solverMessage && (
        <div className="rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-xs text-[#0F172A]">
          {solverMessage}
        </div>
      )}

      {/* Diagnósticos de inviabilidad del solver */}
      {solverDiagnostics.length > 0 && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 space-y-2">
          <p className="text-xs font-semibold text-red-800 flex items-center gap-1.5">
            <AlertCircle className="h-4 w-4" aria-hidden="true" />
            <span>Diagnóstico de conflicto ({solverDiagnostics.length})</span>
          </p>
          <ul className="space-y-1.5 text-xs text-red-700">
            {solverDiagnostics.map((d, idx) => (
              <li key={idx} className="bg-white/70 rounded-lg p-2 border border-red-100">
                <p className="font-medium">{d.message}</p>
                {d.suggestions.length > 0 && (
                  <p className="text-[11px] text-slate-600 mt-0.5">
                    Sugerencia: {d.suggestions.join(' ')}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Panel de validación independiente */}
      {validation && (
        <div
          className={cn(
            'rounded-xl border p-4 space-y-2',
            validation.valid
              ? 'border-emerald-200 bg-emerald-50'
              : 'border-red-200 bg-red-50',
          )}
        >
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-1.5">
              {validation.valid ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              ) : (
                <AlertTriangle className="h-4 w-4 text-red-600" aria-hidden="true" />
              )}
              {validation.valid
                ? 'Horario válido (listo para publicar)'
                : `${validation.errors.length} error(es) bloqueantes`}
            </span>
            <span className="text-slate-600">
              {validation.warnings.length} advertencia(s)
            </span>
          </div>

          {validation.errors.length > 0 && (
            <div className="max-h-48 overflow-y-auto space-y-1.5">
              {validation.errors.map((err, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => {
                    if (err.date) {
                      const idx = weekDates.indexOf(err.date);
                      if (idx >= 0) {
                        setActiveDayIdx(idx);
                        setViewMode('day');
                      }
                    }
                  }}
                  className="w-full text-left rounded-lg bg-white p-2 text-xs text-red-700 border border-red-100 hover:border-red-300"
                >
                  <span className="font-semibold">[{err.code}]</span> {err.message}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {loading ? (
        <div className="h-40 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
      ) : !currentSchedule ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-8 text-center text-sm text-slate-500">
          No hay horarios registrados para la semana del {weekStart}.
        </div>
      ) : viewMode === 'day' ? (
        <div className="space-y-3">
          {/* Selector de día táctil */}
          <div className="grid grid-cols-7 gap-1">
            {weekDates.map((d, idx) => (
              <button
                key={d}
                type="button"
                onClick={() => setActiveDayIdx(idx)}
                className={cn(
                  'rounded-xl py-2 text-center border transition-colors',
                  activeDayIdx === idx
                    ? 'bg-[#4F46E5] border-[#4F46E5] text-white'
                    : 'bg-white border-[#E2E8F0] text-slate-700',
                )}
              >
                <div className="text-[11px] font-semibold">{DAY_LABELS[idx]}</div>
                <div className="text-[10px] opacity-80">{d.slice(8)}</div>
              </button>
            ))}
          </div>

          {/* Tarjetas por colaborador para el día seleccionado */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {employees.map((emp) => {
              const workDate = weekDates[activeDayIdx];
              const a = assignmentMap.get(`${emp.id}_${workDate}`);
              const areaName = a?.effective_area_id
                ? areasById[a.effective_area_id]?.code
                : emp.primary_area_code;

              return (
                <button
                  key={emp.id}
                  type="button"
                  data-testid={`day-card-${emp.employee_code}`}
                  disabled={!canEdit || currentSchedule.status !== 'draft'}
                  onClick={() => openCellEditor(emp, workDate)}
                  className="text-left rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-sm hover:border-[#4F46E5] disabled:opacity-90 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[#4F46E5]">
                        {emp.employee_code}
                      </span>
                      <span className="text-sm font-medium truncate">
                        {emp.display_name}
                      </span>
                      {a?.locked && (
                        <Lock className="h-3.5 w-3.5 text-amber-600" aria-label="Bloqueado" />
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {emp.primary_area_name}
                    </p>
                  </div>

                  <div className="text-right shrink-0">
                    {a?.status === 'WORK' &&
                    a.start_minute !== null &&
                    a.end_minute !== null ? (
                      <>
                        <p className="text-xs font-semibold text-[#0F172A]">
                          {formatMinutesAsTime(a.start_minute)} –{' '}
                          {formatMinutesAsTime(a.end_minute)}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Área {areaName}
                          {a.task_assignments.length > 0
                            ? ` · ${a.task_assignments
                                .map((t) => tasksById[t.task_id]?.name ?? 'Tarea')
                                .join(', ')}`
                            : ''}
                        </p>
                      </>
                    ) : (
                      <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
                        {a?.status === 'REST'
                          ? 'Descanso'
                          : a?.status === 'APPROVED_ABSENCE'
                            ? 'Ausencia'
                            : 'Sin asignar'}
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        /* Matriz semanal desplazable */
        <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-white shadow-sm">
          <table className="min-w-[820px] w-full text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-slate-600">
                <th className="sticky left-0 bg-[#F8FAFC] z-10 px-3 py-2.5 text-left font-semibold">
                  Colaborador
                </th>
                {weekDates.map((d, idx) => (
                  <th key={d} className="px-2 py-2.5 text-center font-semibold">
                    {DAY_LABELS[idx]} {d.slice(8)}
                  </th>
                ))}
                <th className="px-3 py-2.5 text-right font-semibold">Prog / Obj</th>
              </tr>
            </thead>
            <tbody>
              {employees.map((emp) => {
                const m = validation?.metrics.employees[emp.id];
                const workedMin = m
                  ? m.worked_minutes
                  : weekDates.reduce((acc, wd) => {
                      const row = assignmentMap.get(`${emp.id}_${wd}`);
                      if (
                        row?.status === 'WORK' &&
                        row.start_minute !== null &&
                        row.end_minute !== null
                      ) {
                        return acc + (row.end_minute - row.start_minute);
                      }
                      return acc;
                    }, 0);
                const targetMin = m
                  ? m.effective_target_minutes
                  : (emp.contract?.weekly_minutes ?? 0);

                return (
                  <tr
                    key={emp.id}
                    className="border-b border-slate-100 last:border-b-0"
                  >
                    <td className="sticky left-0 bg-white z-10 px-3 py-2 font-medium whitespace-nowrap">
                      <span className="font-mono text-[#4F46E5] mr-1.5">
                        {emp.employee_code}
                      </span>
                      {emp.display_name}
                    </td>
                    {weekDates.map((wd) => {
                      const a = assignmentMap.get(`${emp.id}_${wd}`);
                      return (
                        <td key={wd} className="p-1 text-center">
                          <button
                            type="button"
                            disabled={!canEdit || currentSchedule.status !== 'draft'}
                            onClick={() => openCellEditor(emp, wd)}
                            className={cn(
                              'w-full rounded-lg border px-1.5 py-1.5 text-[11px] leading-tight transition-colors',
                              a?.status === 'WORK'
                                ? 'bg-indigo-50/70 border-indigo-200 text-[#0F172A]'
                                : 'bg-slate-50 border-slate-200 text-slate-500',
                            )}
                          >
                            {a?.status === 'WORK' &&
                            a.start_minute !== null &&
                            a.end_minute !== null ? (
                              <div>
                                <div className="font-semibold">
                                  {formatMinutesAsTime(a.start_minute).slice(0, 5)}–
                                  {formatMinutesAsTime(a.end_minute).slice(0, 5)}
                                </div>
                                <div className="text-[10px] text-slate-500">
                                  {areasById[a.effective_area_id ?? '']?.code ?? ''}
                                  {a.locked ? ' 🔒' : ''}
                                </div>
                              </div>
                            ) : (
                              <span>{a?.status === 'REST' ? 'Desc' : '—'}</span>
                            )}
                          </button>
                        </td>
                      );
                    })}
                    <td className="px-3 py-2 text-right whitespace-nowrap font-mono">
                      {formatDuration(workedMin)} / {formatDuration(targetMin)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Bottom-sheet editor de celda */}
      {editTarget && (
        <div
          className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-slate-900/40"
          role="dialog"
          aria-modal="true"
          aria-label="Editar asignación"
        >
          <div className="w-full md:max-w-md rounded-t-2xl md:rounded-2xl bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
              <div>
                <h2 className="text-base font-semibold text-[#0F172A]">
                  {editTarget.employee.employee_code} · {editTarget.workDate}
                </h2>
                <p className="text-xs text-slate-500">
                  {editTarget.employee.display_name}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEditTarget(null)}
                aria-label="Cerrar editor"
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleSaveCell} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Estado del día
                </label>
                <select
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value as AssignmentStatus)}
                  className="w-full rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                >
                  <option value="WORK">Trabajo</option>
                  <option value="REST">Descanso</option>
                  <option value="APPROVED_ABSENCE">Ausencia aprobada</option>
                  <option value="NOT_SCHEDULED">Sin programar</option>
                </select>
              </div>

              {editStatus === 'WORK' && (
                <>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Plantilla de turno
                    </label>
                    <select
                      value={editTemplateId}
                      onChange={(e) => setEditTemplateId(e.target.value)}
                      className="w-full rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                    >
                      {templates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.code} ({formatMinutesAsTime(t.start_minute)}–
                          {formatMinutesAsTime(t.end_minute)})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Área efectiva
                    </label>
                    <select
                      value={editAreaId}
                      onChange={(e) => setEditAreaId(e.target.value)}
                      className="w-full rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                    >
                      {areas.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name} ({a.code})
                        </option>
                      ))}
                    </select>
                  </div>
                </>
              )}

              <label className="flex items-center gap-2 text-sm text-slate-700 pt-1">
                <input
                  type="checkbox"
                  checked={editLocked}
                  onChange={(e) => setEditLocked(e.target.checked)}
                />
                {editLocked ? (
                  <Lock className="h-4 w-4 text-amber-600" aria-hidden="true" />
                ) : (
                  <Unlock className="h-4 w-4 text-slate-400" aria-hidden="true" />
                )}
                <span>Bloquear en regeneración parcial</span>
              </label>

              {cellError && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {cellError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditTarget(null)}
                  className="rounded-xl border border-[#E2E8F0] px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={savingCell}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {savingCell && (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  )}
                  <span>Guardar</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal de confirmación de publicación */}
      {publishConfirmOpen && currentSchedule && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Confirmar publicación"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl space-y-4">
            <h2 className="text-base font-semibold text-[#0F172A]">
              ¿Publicar horario v{currentSchedule.version}?
            </h2>
            <p className="text-xs text-slate-600 leading-relaxed">
              Al publicar, el horario se validará íntegramente en el servidor y
              quedará inmutable. Cualquier versión publicada previa de esta
              semana pasará a estado sustituido.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPublishConfirmOpen(false)}
                className="rounded-xl border border-[#E2E8F0] px-4 py-2 text-xs font-medium text-slate-700"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={publishing}
                onClick={() => void handlePublish()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                {publishing && (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                )}
                <span>Confirmar publicación</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
