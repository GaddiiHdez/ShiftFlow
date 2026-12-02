import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Building2,
  FolderKanban,
  Loader2,
  Plus,
  Save,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { useAuth } from '@/app/AuthContext';
import { ApiError, apiFetch, formatMinutesAsTime } from '@/lib/api';
import { MEXICAN_TIMEZONES } from '@/features/settings/constants';
import { SuperadminOrgTab } from '@/features/settings/SuperadminOrgTab';
import { SuperadminUsersTab } from '@/features/settings/SuperadminUsersTab';
import type {
  Area,
  AuthorizedBranch,
  BranchItem,
  BranchPolicy,
  Position,
  Skill,
} from '@/types/api';

type SettingsTab = 'sucursal' | 'empresa' | 'usuarios';

function minutesToTimeInput(minutes: number): string {
  const safe = Math.max(0, Math.min(1439, minutes));
  const h = String(Math.floor(safe / 60)).padStart(2, '0');
  const m = String(safe % 60).padStart(2, '0');
  return `${h}:${m}`;
}

function timeInputToMinutes(value: string, fallback: number): number {
  const [hStr, mStr] = value.split(':');
  const h = Number(hStr);
  const m = Number(mStr);
  if (Number.isNaN(h) || Number.isNaN(m)) return fallback;
  return h * 60 + m;
}

export function SettingsView({ branch }: { branch: AuthorizedBranch | null }) {
  const { user, refreshSession } = useAuth();
  const isSuperadmin = Boolean(user?.is_superadmin);
  const canEditBranch = Boolean(isSuperadmin || branch?.role === 'admin');
  const canEditCatalog = Boolean(
    isSuperadmin || branch?.role === 'admin' || branch?.role === 'manager',
  );

  const [tab, setTab] = useState<SettingsTab>(branch ? 'sucursal' : 'empresa');
  const [policy, setPolicy] = useState<BranchPolicy | null>(null);
  const [allBranches, setAllBranches] = useState<BranchItem[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [loading, setLoading] = useState(Boolean(branch));
  const [error, setError] = useState<string | null>(null);

  // Estado editable de sucursal y política
  const [branchName, setBranchName] = useState(branch?.name ?? '');
  const [branchTimezone, setBranchTimezone] = useState(
    branch?.timezone ?? 'America/Mazatlan',
  );
  const [savingBranch, setSavingBranch] = useState(false);

  const [dayStart, setDayStart] = useState('06:00');
  const [nightStart, setNightStart] = useState('20:00');
  const [nightThreshold, setNightThreshold] = useState(210);
  const [limitDay, setLimitDay] = useState(480);
  const [limitMixed, setLimitMixed] = useState(450);
  const [limitNight, setLimitNight] = useState(420);
  const [minRest, setMinRest] = useState(480);
  const [strictMix, setStrictMix] = useState(false);
  const [certified, setCertified] = useState(false);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(
    null,
  );

  // Alta rápida de catálogo de sucursal
  const [areaCode, setAreaCode] = useState('');
  const [areaName, setAreaName] = useState('');
  const [posAreaId, setPosAreaId] = useState('');
  const [posCode, setPosCode] = useState('');
  const [posName, setPosName] = useState('');
  const [skillCode, setSkillCode] = useState('');
  const [skillName, setSkillName] = useState('');

  const loadData = useCallback(async () => {
    setError(null);
    if (isSuperadmin) {
      try {
        const branchList = await apiFetch<BranchItem[]>('/branches');
        setAllBranches(branchList);
      } catch {
        // se maneja abajo si falla sucursal
      }
    }

    if (!branch) {
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const [pol, areaList, posList, skillList] = await Promise.all([
        apiFetch<BranchPolicy>(`/branches/${branch.branch_id}/policy`),
        apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
        apiFetch<Position[]>(`/branches/${branch.branch_id}/positions`),
        apiFetch<Skill[]>(`/branches/${branch.branch_id}/skills`),
      ]);
      setPolicy(pol);
      setAreas(areaList);
      setPositions(posList);
      setSkills(skillList);
      if (areaList.length > 0 && !posAreaId) {
        setPosAreaId(areaList[0].id);
      }
      setBranchName(branch.name);
      setBranchTimezone(branch.timezone);
      setDayStart(minutesToTimeInput(pol.config.day_start));
      setNightStart(minutesToTimeInput(pol.config.night_start));
      setNightThreshold(pol.config.night_threshold_minutes);
      setLimitDay(pol.config.limits.day);
      setLimitMixed(pol.config.limits.mixed);
      setLimitNight(pol.config.limits.night);
      setMinRest(pol.config.minimum_rest_between_minutes);
      setStrictMix(Boolean(pol.config.strict_shift_mix_enabled));
      setCertified(!pol.review_required);
    } catch {
      setError('No se pudo cargar la configuración de la sucursal.');
    } finally {
      setLoading(false);
    }
  }, [branch, isSuperadmin, posAreaId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleReloadAll() {
    await refreshSession();
    await loadData();
  }

  async function handleSaveBranch(event: FormEvent) {
    event.preventDefault();
    if (!branch) return;
    setSavingBranch(true);
    setNotice(null);
    try {
      await apiFetch(`/branches/${branch.branch_id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: branchName.trim(),
          timezone: branchTimezone,
        }),
      });
      await refreshSession();
      setNotice({ ok: true, text: 'Datos de la sucursal actualizados.' });
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo actualizar la sucursal.',
      });
    } finally {
      setSavingBranch(false);
    }
  }

  async function handleSavePolicy(event: FormEvent) {
    event.preventDefault();
    if (!branch) return;
    setSavingPolicy(true);
    setNotice(null);
    try {
      const updated = await apiFetch<BranchPolicy>(
        `/branches/${branch.branch_id}/policy`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            review_required: !certified,
            config: {
              day_start: timeInputToMinutes(dayStart, 360),
              night_start: timeInputToMinutes(nightStart, 1200),
              night_threshold_minutes: nightThreshold,
              limits: {
                day: limitDay,
                mixed: limitMixed,
                night: limitNight,
              },
              minimum_rest_between_minutes: minRest,
              review_required: !certified,
              strict_shift_mix_enabled: strictMix,
            },
          }),
        },
      );
      setPolicy(updated);
      setNotice({
        ok: true,
        text: `Política guardada (v${updated.version}).`,
      });
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo guardar la política.',
      });
    } finally {
      setSavingPolicy(false);
    }
  }

  async function handleCreateArea(event: FormEvent) {
    event.preventDefault();
    if (!branch || !areaCode.trim() || !areaName.trim()) return;
    try {
      await apiFetch(`/branches/${branch.branch_id}/areas`, {
        method: 'POST',
        body: JSON.stringify({
          code: areaCode.trim().toUpperCase(),
          name: areaName.trim(),
        }),
      });
      setAreaCode('');
      setAreaName('');
      await loadData();
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError ? err.detail : 'No se pudo crear el área.',
      });
    }
  }

  async function handleCreatePosition(event: FormEvent) {
    event.preventDefault();
    if (!branch || !posAreaId || !posCode.trim() || !posName.trim()) return;
    try {
      await apiFetch(`/branches/${branch.branch_id}/positions`, {
        method: 'POST',
        body: JSON.stringify({
          area_id: posAreaId,
          code: posCode.trim().toUpperCase(),
          name: posName.trim(),
        }),
      });
      setPosCode('');
      setPosName('');
      await loadData();
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError ? err.detail : 'No se pudo crear el puesto.',
      });
    }
  }

  async function handleCreateSkill(event: FormEvent) {
    event.preventDefault();
    if (!branch || !skillCode.trim() || !skillName.trim()) return;
    try {
      await apiFetch(`/branches/${branch.branch_id}/skills`, {
        method: 'POST',
        body: JSON.stringify({
          code: skillCode.trim().toUpperCase(),
          name: skillName.trim(),
        }),
      });
      setSkillCode('');
      setSkillName('');
      await loadData();
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo crear la habilidad.',
      });
    }
  }

  return (
    <div className="space-y-4 max-w-3xl">
      {isSuperadmin && (
        <div
          role="tablist"
          aria-label="Opciones de configuración"
          className="flex flex-wrap gap-2 rounded-xl border border-[#E2E8F0] bg-white p-1.5 shadow-sm"
        >
          {branch && (
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'sucursal'}
              onClick={() => setTab('sucursal')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                tab === 'sucursal'
                  ? 'bg-[#4F46E5] text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sucursal y política</span>
            </button>
          )}
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'empresa'}
            onClick={() => setTab('empresa')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'empresa'
                ? 'bg-[#4F46E5] text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Empresa y sucursales</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'usuarios'}
            onClick={() => setTab('usuarios')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'usuarios'
                ? 'bg-[#4F46E5] text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Usuarios y roles</span>
          </button>
        </div>
      )}

      {tab === 'empresa' && isSuperadmin ? (
        <SuperadminOrgTab branches={allBranches} onReload={handleReloadAll} />
      ) : tab === 'usuarios' && isSuperadmin && user ? (
        <SuperadminUsersTab
          branches={allBranches}
          currentUserId={user.id}
        />
      ) : !branch ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-600">
          Selecciona o crea una sucursal para configurarla.
        </div>
      ) : loading ? (
        <div className="h-40 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
      ) : error || !policy ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error ?? 'Política no encontrada.'}
        </div>
      ) : (
        <div className="space-y-4">
          {policy.review_required && (
            <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <AlertTriangle
                className="h-5 w-5 text-amber-600 shrink-0 mt-0.5"
                aria-hidden="true"
              />
              <div>
                <p className="font-semibold">Política demo sin certificar</p>
                <p className="text-xs text-amber-800 mt-0.5">
                  Estos valores son parámetros de ejemplo. Verifica las reglas
                  laborales aplicables antes de publicar horarios reales.
                </p>
              </div>
            </div>
          )}

          {notice && (
            <div
              className={`rounded-xl border px-4 py-2.5 text-xs ${
                notice.ok
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-red-200 bg-red-50 text-red-700'
              }`}
            >
              {notice.text}
            </div>
          )}

          {/* Configuración general de la sucursal */}
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-[#0F172A]">
                  {branch.name}
                </h2>
                <p className="text-xs text-slate-500">
                  Política v{policy.version} · Vigente desde{' '}
                  {policy.effective_from}
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-[#4F46E5]">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                {isSuperadmin ? 'superadmin' : branch.role}
              </span>
            </div>

            {canEditBranch ? (
              <form
                onSubmit={handleSaveBranch}
                className="grid gap-3 sm:grid-cols-2 pt-3 border-t border-[#E2E8F0]"
              >
                <div>
                  <label
                    htmlFor="branch-name-input"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Nombre de la sucursal
                  </label>
                  <input
                    id="branch-name-input"
                    type="text"
                    required
                    minLength={2}
                    value={branchName}
                    onChange={(e) => setBranchName(e.target.value)}
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
                  />
                </div>
                <div>
                  <label
                    htmlFor="branch-tz-select"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Zona horaria
                  </label>
                  <select
                    id="branch-tz-select"
                    value={branchTimezone}
                    onChange={(e) => setBranchTimezone(e.target.value)}
                    className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
                  >
                    {MEXICAN_TIMEZONES.map((tz) => (
                      <option key={tz.value} value={tz.value}>
                        {tz.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <button
                    type="submit"
                    disabled={savingBranch}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
                  >
                    {savingBranch ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Save className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>Guardar sucursal</span>
                  </button>
                </div>
              </form>
            ) : (
              <dl className="grid grid-cols-2 gap-3 text-sm pt-2 border-t border-[#E2E8F0]">
                <div>
                  <dt className="text-xs text-slate-500">Zona horaria</dt>
                  <dd className="font-medium text-[#0F172A]">
                    {branch.timezone}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Periodo diurno</dt>
                  <dd className="font-medium text-[#0F172A]">
                    {formatMinutesAsTime(policy.config.day_start)} –{' '}
                    {formatMinutesAsTime(policy.config.night_start)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">
                    Límite diurno / mixto / nocturno
                  </dt>
                  <dd className="font-medium text-[#0F172A]">
                    {policy.config.limits.day} / {policy.config.limits.mixed} /{' '}
                    {policy.config.limits.night} min
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">
                    Descanso mínimo interjornada
                  </dt>
                  <dd className="font-medium text-[#0F172A]">
                    {policy.config.minimum_rest_between_minutes} min (
                    {policy.config.minimum_rest_between_minutes / 60} h)
                  </dd>
                </div>
              </dl>
            )}
          </div>

          {/* Editor de política laboral (admin / superadmin) */}
          {canEditBranch && (
            <form
              onSubmit={handleSavePolicy}
              className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4"
            >
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Política laboral de la sucursal
              </h3>
              <div className="grid gap-3 grid-cols-2 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="policy-day-start"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Inicio diurno
                  </label>
                  <input
                    id="policy-day-start"
                    type="time"
                    value={dayStart}
                    onChange={(e) => setDayStart(e.target.value)}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-night-start"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Inicio nocturno
                  </label>
                  <input
                    id="policy-night-start"
                    type="time"
                    value={nightStart}
                    onChange={(e) => setNightStart(e.target.value)}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-night-threshold"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Umbral nocturno (min)
                  </label>
                  <input
                    id="policy-night-threshold"
                    type="number"
                    min={60}
                    max={480}
                    value={nightThreshold}
                    onChange={(e) => setNightThreshold(Number(e.target.value))}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-limit-day"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Límite diurno (min)
                  </label>
                  <input
                    id="policy-limit-day"
                    type="number"
                    min={120}
                    max={720}
                    value={limitDay}
                    onChange={(e) => setLimitDay(Number(e.target.value))}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-limit-mixed"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Límite mixto (min)
                  </label>
                  <input
                    id="policy-limit-mixed"
                    type="number"
                    min={120}
                    max={720}
                    value={limitMixed}
                    onChange={(e) => setLimitMixed(Number(e.target.value))}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-limit-night"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Límite nocturno (min)
                  </label>
                  <input
                    id="policy-limit-night"
                    type="number"
                    min={120}
                    max={720}
                    value={limitNight}
                    onChange={(e) => setLimitNight(Number(e.target.value))}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="policy-min-rest"
                    className="block text-[11px] font-medium text-slate-600 mb-1"
                  >
                    Descanso mínimo (min)
                  </label>
                  <input
                    id="policy-min-rest"
                    type="number"
                    min={240}
                    max={1440}
                    value={minRest}
                    onChange={(e) => setMinRest(Number(e.target.value))}
                    className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                  />
                </div>
              </div>

              <div className="space-y-2 pt-2 border-t border-[#E2E8F0]">
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={strictMix}
                    onChange={(e) => setStrictMix(e.target.checked)}
                  />
                  <span>Exigir mezcla estricta de turnos</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={certified}
                    onChange={(e) => setCertified(e.target.checked)}
                  />
                  <span>
                    Marcar política como verificada/certificada para operación
                    real
                  </span>
                </label>
              </div>

              <button
                type="submit"
                disabled={savingPolicy}
                className="inline-flex items-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {savingPolicy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                <span>Guardar nueva versión de política</span>
              </button>
            </form>
          )}

          {/* Catálogos operativos de la sucursal */}
          {canEditCatalog && (
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Catálogos de la sucursal (Áreas, Puestos y Habilidades)
              </h3>

              <div className="grid gap-4 md:grid-cols-3">
                {/* Áreas */}
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-700">
                    Áreas ({areas.length})
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {areas.map((a) => (
                      <span
                        key={a.id}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        {a.code} · {a.name}
                      </span>
                    ))}
                  </div>
                  <form onSubmit={handleCreateArea} className="space-y-1.5">
                    <input
                      type="text"
                      placeholder="Código (ej. CAJA)"
                      value={areaCode}
                      onChange={(e) => setAreaCode(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Nombre del área"
                      value={areaName}
                      onChange={(e) => setAreaName(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-[#4F46E5] hover:bg-indigo-50"
                    >
                      <Plus className="h-3 w-3" aria-hidden="true" />
                      <span>Agregar área</span>
                    </button>
                  </form>
                </div>

                {/* Puestos */}
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-700">
                    Puestos ({positions.length})
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {positions.map((p) => (
                      <span
                        key={p.id}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        {p.code} · {p.name}
                      </span>
                    ))}
                  </div>
                  <form onSubmit={handleCreatePosition} className="space-y-1.5">
                    <select
                      value={posAreaId}
                      onChange={(e) => setPosAreaId(e.target.value)}
                      aria-label="Área del puesto"
                      className="w-full rounded-lg border border-[#E2E8F0] px-2 py-1.5 text-xs bg-white"
                    >
                      {areas.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      placeholder="Código (ej. POS-CAJA)"
                      value={posCode}
                      onChange={(e) => setPosCode(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Nombre del puesto"
                      value={posName}
                      onChange={(e) => setPosName(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-[#4F46E5] hover:bg-indigo-50"
                    >
                      <Plus className="h-3 w-3" aria-hidden="true" />
                      <span>Agregar puesto</span>
                    </button>
                  </form>
                </div>

                {/* Habilidades */}
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-700">
                    Habilidades ({skills.length})
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {skills.map((s) => (
                      <span
                        key={s.id}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        {s.code} · {s.name}
                      </span>
                    ))}
                  </div>
                  <form onSubmit={handleCreateSkill} className="space-y-1.5">
                    <input
                      type="text"
                      placeholder="Código (ej. APERTURA)"
                      value={skillCode}
                      onChange={(e) => setSkillCode(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Nombre de habilidad"
                      value={skillName}
                      onChange={(e) => setSkillName(e.target.value)}
                      className="w-full rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-[#4F46E5] hover:bg-indigo-50"
                    >
                      <Plus className="h-3 w-3" aria-hidden="true" />
                      <span>Agregar habilidad</span>
                    </button>
                  </form>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
