import { useEffect, useState, type FormEvent } from 'react';
import {
  Building2,
  CheckCircle2,
  Globe,
  Loader2,
  Palette,
  Plus,
  RotateCcw,
  Save,
  Server,
} from 'lucide-react';
import { useAuth } from '@/app/AuthContext';
import { MEXICAN_TIMEZONES } from '@/features/settings/constants';
import {
  ApiError,
  apiFetch,
  checkServerHealth,
  getApiBaseUrl,
  getDefaultApiBaseUrl,
  normalizeApiBaseUrl,
  setApiBaseUrl,
} from '@/lib/api';
import type { BranchItem, OrganizationInfo } from '@/types/api';

const BRAND_PRESETS = [
  '#4F46E5',
  '#0F766E',
  '#0284C7',
  '#7C3AED',
  '#DC2626',
  '#D97706',
  '#0F172A',
];

interface SuperadminOrgTabProps {
  branches: BranchItem[];
  onReload: () => Promise<void>;
}

export function SuperadminOrgTab({
  branches,
  onReload,
}: SuperadminOrgTabProps) {
  const { selectedBranch, setSelectedBranchId } = useAuth();
  const [orgName, setOrgName] = useState('');
  const [orgSubtitle, setOrgSubtitle] = useState('');
  const [brandColor, setBrandColor] = useState('#4F46E5');
  const [loadingOrg, setLoadingOrg] = useState(true);
  const [savingOrg, setSavingOrg] = useState(false);
  const [orgNotice, setOrgNotice] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  // Alta y edición de sucursales
  const [newBranchName, setNewBranchName] = useState('');
  const [newBranchTz, setNewBranchTz] = useState('America/Mazatlan');
  const [creatingBranch, setCreatingBranch] = useState(false);
  const [editingBranchId, setEditingBranchId] = useState<string | null>(null);
  const [editBranchName, setEditBranchName] = useState('');
  const [editBranchTz, setEditBranchTz] = useState('America/Mazatlan');
  const [editBranchActive, setEditBranchActive] = useState(true);
  const [branchNotice, setBranchNotice] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  // Apunte al backend (oculto del login, reservado para Superadmin)
  const [serverOpen, setServerOpen] = useState(false);
  const [serverUrl, setServerUrl] = useState(() => getApiBaseUrl());
  const [testingServer, setTestingServer] = useState(false);
  const [serverNotice, setServerNotice] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  useEffect(() => {
    let active = true;
    async function loadOrg() {
      setLoadingOrg(true);
      try {
        const org = await apiFetch<OrganizationInfo>('/organization');
        if (active) {
          setOrgName(org.name);
          setOrgSubtitle(org.subtitle ?? '');
          setBrandColor(org.brand_color || '#4F46E5');
        }
      } catch {
        // fallback handled cleanly
      } finally {
        if (active) setLoadingOrg(false);
      }
    }
    void loadOrg();
    return () => {
      active = false;
    };
  }, []);

  async function handleSaveOrg(event: FormEvent) {
    event.preventDefault();
    setSavingOrg(true);
    setOrgNotice(null);
    try {
      await apiFetch<OrganizationInfo>('/organization', {
        method: 'PATCH',
        body: JSON.stringify({
          name: orgName.trim(),
          subtitle: orgSubtitle.trim(),
          brand_color: brandColor,
        }),
      });
      await onReload();
      setOrgNotice({
        ok: true,
        text: 'Personalización de la empresa actualizada.',
      });
    } catch (err) {
      setOrgNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo actualizar la empresa.',
      });
    } finally {
      setSavingOrg(false);
    }
  }

  async function handleCreateBranch(event: FormEvent) {
    event.preventDefault();
    if (!newBranchName.trim()) return;
    setCreatingBranch(true);
    setBranchNotice(null);
    try {
      const created = await apiFetch<BranchItem>('/branches', {
        method: 'POST',
        body: JSON.stringify({
          name: newBranchName.trim(),
          timezone: newBranchTz,
          locale: 'es-MX',
        }),
      });
      setNewBranchName('');
      await onReload();
      setSelectedBranchId(created.id);
      setBranchNotice({
        ok: true,
        text: `Sucursal "${created.name}" creada con política inicial.`,
      });
    } catch (err) {
      setBranchNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo crear la sucursal.',
      });
    } finally {
      setCreatingBranch(false);
    }
  }

  function startEditBranch(b: BranchItem) {
    setEditingBranchId(b.id);
    setEditBranchName(b.name);
    setEditBranchTz(b.timezone);
    setEditBranchActive(b.active);
    setBranchNotice(null);
  }

  async function handleSaveBranch(branchId: string) {
    setBranchNotice(null);
    try {
      await apiFetch<BranchItem>(`/branches/${branchId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: editBranchName.trim(),
          timezone: editBranchTz,
          active: editBranchActive,
        }),
      });
      setEditingBranchId(null);
      await onReload();
      setBranchNotice({ ok: true, text: 'Sucursal actualizada.' });
    } catch (err) {
      setBranchNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo guardar la sucursal.',
      });
    }
  }

  async function handleTestServer() {
    setTestingServer(true);
    setServerNotice(null);
    const normalized = normalizeApiBaseUrl(serverUrl);
    setServerUrl(normalized);
    try {
      const ok = await checkServerHealth(normalized);
      setServerNotice({
        ok,
        text: ok
          ? `Conexión exitosa con ${normalized}`
          : 'El servidor respondió con error.',
      });
    } catch {
      setServerNotice({
        ok: false,
        text: `No se pudo alcanzar ${normalized || 'la URL indicada'}.`,
      });
    } finally {
      setTestingServer(false);
    }
  }

  function handleSaveServerUrl() {
    const normalized = normalizeApiBaseUrl(serverUrl);
    if (!normalized) return;
    setServerUrl(normalized);
    setApiBaseUrl(normalized);
    setServerNotice({
      ok: true,
      text: `URL guardada: ${normalized}`,
    });
  }

  function handleResetServerUrl() {
    const def = getDefaultApiBaseUrl();
    setServerUrl(def);
    setApiBaseUrl(def);
    setServerNotice({
      ok: true,
      text: `Restablecido al servidor predeterminado (${def}).`,
    });
  }

  return (
    <div className="space-y-4">
      {/* Personalización de la empresa */}
      <form
        onSubmit={handleSaveOrg}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4"
      >
        <div className="flex items-center gap-2">
          <Palette className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Personalización de la empresa
          </h3>
        </div>

        {loadingOrg ? (
          <div className="h-24 rounded-lg bg-slate-100 animate-pulse" />
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="org-name"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Nombre de la empresa
              </label>
              <input
                id="org-name"
                type="text"
                required
                minLength={2}
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                placeholder="Mi Empresa"
                className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
              />
            </div>

            <div>
              <label
                htmlFor="org-subtitle"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Subtítulo o giro
              </label>
              <input
                id="org-subtitle"
                type="text"
                value={orgSubtitle}
                onChange={(e) => setOrgSubtitle(e.target.value)}
                placeholder="Operación y turnos"
                className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
              />
            </div>

            <div className="sm:col-span-2">
              <span className="block text-xs font-medium text-slate-700 mb-1.5">
                Color principal de marca
              </span>
              <div className="flex flex-wrap items-center gap-2">
                {BRAND_PRESETS.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    aria-label={`Color ${preset}`}
                    onClick={() => setBrandColor(preset)}
                    style={{ backgroundColor: preset }}
                    className={`h-7 w-7 rounded-full border-2 transition-transform ${
                      brandColor.toUpperCase() === preset
                        ? 'border-[#0F172A] scale-110'
                        : 'border-white shadow-sm'
                    }`}
                  />
                ))}
                <input
                  type="color"
                  aria-label="Selector de color"
                  value={brandColor}
                  onChange={(e) => setBrandColor(e.target.value.toUpperCase())}
                  className="h-8 w-10 rounded-lg border border-[#E2E8F0] cursor-pointer"
                />
                <span className="text-xs font-mono text-slate-600">
                  {brandColor}
                </span>
              </div>
            </div>
          </div>
        )}

        {orgNotice && (
          <p
            className={`text-xs ${orgNotice.ok ? 'text-emerald-700' : 'text-red-600'}`}
          >
            {orgNotice.text}
          </p>
        )}

        <button
          type="submit"
          disabled={savingOrg || loadingOrg}
          className="inline-flex items-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {savingOrg ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <Save className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>Guardar empresa</span>
        </button>
      </form>

      {/* Sucursales de la organización */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-center gap-2">
          <Building2 className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Sucursales de la empresa
          </h3>
        </div>

        <form
          onSubmit={handleCreateBranch}
          className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] items-end bg-[#F8FAFC] p-3 rounded-xl border border-[#E2E8F0]"
        >
          <div>
            <label
              htmlFor="new-branch-name"
              className="block text-[11px] font-medium text-slate-600 mb-1"
            >
              Nueva sucursal
            </label>
            <input
              id="new-branch-name"
              type="text"
              required
              minLength={2}
              value={newBranchName}
              onChange={(e) => setNewBranchName(e.target.value)}
              placeholder="Ej. Sucursal Centro"
              className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
            />
          </div>
          <div>
            <label
              htmlFor="new-branch-tz"
              className="block text-[11px] font-medium text-slate-600 mb-1"
            >
              Zona horaria
            </label>
            <select
              id="new-branch-tz"
              value={newBranchTz}
              onChange={(e) => setNewBranchTz(e.target.value)}
              className="w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-2 text-xs text-[#0F172A]"
            >
              {MEXICAN_TIMEZONES.map((tz) => (
                <option key={tz.value} value={tz.value}>
                  {tz.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={creatingBranch}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#4F46E5] px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{creatingBranch ? 'Creando...' : 'Agregar'}</span>
          </button>
        </form>

        <div className="space-y-2">
          {branches.map((b) => {
            const isEditing = editingBranchId === b.id;
            return (
              <div
                key={b.id}
                className="rounded-xl border border-[#E2E8F0] p-3 flex flex-col gap-2"
              >
                {isEditing ? (
                  <div className="space-y-2">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <input
                        type="text"
                        value={editBranchName}
                        onChange={(e) => setEditBranchName(e.target.value)}
                        aria-label="Editar nombre de sucursal"
                        className="rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                      />
                      <select
                        value={editBranchTz}
                        onChange={(e) => setEditBranchTz(e.target.value)}
                        aria-label="Editar zona horaria de sucursal"
                        className="rounded-lg border border-[#E2E8F0] px-2.5 py-1.5 text-xs"
                      >
                        {MEXICAN_TIMEZONES.map((tz) => (
                          <option key={tz.value} value={tz.value}>
                            {tz.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <label className="inline-flex items-center gap-1.5 text-xs text-slate-700">
                        <input
                          type="checkbox"
                          checked={editBranchActive}
                          onChange={(e) =>
                            setEditBranchActive(e.target.checked)
                          }
                        />
                        <span>Sucursal activa</span>
                      </label>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => setEditingBranchId(null)}
                          className="rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-xs text-slate-600"
                        >
                          Cancelar
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleSaveBranch(b.id)}
                          className="rounded-lg bg-[#4F46E5] px-2.5 py-1 text-xs font-medium text-white"
                        >
                          Guardar
                        </button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-[#0F172A] truncate">
                          {b.name}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            b.active
                              ? 'bg-emerald-50 text-emerald-700'
                              : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {b.active ? 'Activa' : 'Inactiva'}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 flex items-center gap-1">
                        <Globe className="h-3 w-3" aria-hidden="true" />
                        <span>{b.timezone}</span>
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {b.active && selectedBranch?.branch_id !== b.id && (
                        <button
                          type="button"
                          onClick={() => setSelectedBranchId(b.id)}
                          className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-medium text-[#4F46E5]"
                        >
                          Usar
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => startEditBranch(b)}
                        className="rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Editar
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {branchNotice && (
          <p
            className={`text-xs ${branchNotice.ok ? 'text-emerald-700' : 'text-red-600'}`}
          >
            {branchNotice.text}
          </p>
        )}
      </div>

      {/* Conexión al servidor Railway (solo visible para Superadmin) */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm space-y-3">
        <button
          type="button"
          onClick={() => setServerOpen((v) => !v)}
          className="w-full flex items-center justify-between text-left"
        >
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-slate-500" aria-hidden="true" />
            <div>
              <p className="text-xs font-semibold text-[#0F172A]">
                Servidor de backend (avanzado)
              </p>
              <p className="text-[11px] text-slate-500">
                Configuración de endpoint de Railway reservada para superadmin.
              </p>
            </div>
          </div>
          <span className="text-[11px] font-medium text-[#4F46E5]">
            {serverOpen ? 'Ocultar' : 'Mostrar'}
          </span>
        </button>

        {serverOpen && (
          <div className="pt-2 border-t border-[#E2E8F0] space-y-2.5">
            <label
              htmlFor="superadmin-server-url"
              className="block text-[11px] font-medium text-slate-600"
            >
              URL base del servidor API
            </label>
            <input
              id="superadmin-server-url"
              type="url"
              value={serverUrl}
              onChange={(e) => setServerUrl(e.target.value)}
              className="w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs font-mono text-[#0F172A]"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={testingServer}
                onClick={() => void handleTestServer()}
                className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {testingServer ? 'Probando...' : 'Probar conexión'}
              </button>
              <button
                type="button"
                onClick={handleSaveServerUrl}
                className="rounded-lg bg-[#4F46E5] px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                Guardar URL
              </button>
              <button
                type="button"
                onClick={handleResetServerUrl}
                className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                <span>Predeterminado</span>
              </button>
            </div>
            {serverNotice && (
              <p
                className={`flex items-center gap-1 text-xs ${
                  serverNotice.ok ? 'text-emerald-700' : 'text-red-600'
                }`}
              >
                {serverNotice.ok && (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                )}
                <span>{serverNotice.text}</span>
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
