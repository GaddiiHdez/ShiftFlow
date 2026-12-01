import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Clock,
  Layers,
  Users,
  WifiOff,
} from 'lucide-react';
import { apiFetch, loadReadCache, saveReadCache } from '@/lib/api';
import type {
  Area,
  AuthorizedBranch,
  BranchPolicy,
  EmployeeListResponse,
  ShiftTemplate,
} from '@/types/api';

interface DashboardSummary {
  activeEmployees: number;
  fullTimeCount: number;
  partTimeCount: number;
  areasCount: number;
  approvedShifts: number;
  reviewRequired: boolean;
}

export function DashboardView({
  branch,
  onNavigate,
}: {
  branch: AuthorizedBranch;
  onNavigate: (tab: 'colaboradores' | 'turnos' | 'configuracion') => void;
}) {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [offlineFallback, setOfflineFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      setOfflineFallback(false);
      try {
        const [emps, areas, shifts, policy] = await Promise.all([
          apiFetch<EmployeeListResponse>(
            `/branches/${branch.branch_id}/employees?limit=200`,
          ),
          apiFetch<Area[]>(`/branches/${branch.branch_id}/areas`),
          apiFetch<ShiftTemplate[]>(
            `/branches/${branch.branch_id}/shift-templates`,
          ),
          apiFetch<BranchPolicy>(`/branches/${branch.branch_id}/policy`),
        ]);
        const activeEmps = emps.items.filter((e) => e.active);
        const next: DashboardSummary = {
          activeEmployees: activeEmps.length,
          fullTimeCount: activeEmps.filter(
            (e) => e.contract?.contract_type === 'TC',
          ).length,
          partTimeCount: activeEmps.filter(
            (e) => e.contract?.contract_type === 'TP',
          ).length,
          areasCount: areas.filter((a) => a.active).length,
          approvedShifts: shifts.filter((s) => s.approved && s.active).length,
          reviewRequired: policy.review_required,
        };
        if (active) {
          setSummary(next);
          saveReadCache(`dashboard_${branch.branch_id}`, next);
        }
      } catch {
        const cached = loadReadCache<DashboardSummary>(
          `dashboard_${branch.branch_id}`,
        );
        if (active) {
          if (cached) {
            setSummary(cached);
            setOfflineFallback(true);
          } else {
            setError('No se pudo cargar el resumen de la sucursal.');
          }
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

  if (loading) {
    return (
      <div className="space-y-3">
        <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
        <div className="grid grid-cols-2 gap-3">
          <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
          <div className="h-24 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
        </div>
      </div>
    );
  }

  if (error || !summary) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
      >
        {error ?? 'Resumen no disponible.'}
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-4xl">
      {offlineFallback && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Mostrando datos en caché local (sin conexión al servidor).</span>
        </div>
      )}

      {summary.reviewRequired && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertTriangle
            className="h-5 w-5 text-amber-600 shrink-0 mt-0.5"
            aria-hidden="true"
          />
          <div className="flex-1">
            <p className="font-semibold">Política demo pendiente de revisión</p>
            <p className="text-xs text-amber-800 mt-0.5">
              Los límites de jornada (480/450/420 min) y descanso mínimo (8 h)
              son parámetros de prueba y deben revisarse antes de operar en
              producción.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        <button
          type="button"
          onClick={() => onNavigate('colaboradores')}
          className="text-left rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm hover:border-[#4F46E5] transition-colors"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Plantilla activa</span>
            <Users className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A]">
            {summary.activeEmployees}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {summary.fullTimeCount} TC · {summary.partTimeCount} TP
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('turnos')}
          className="text-left rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm hover:border-[#4F46E5] transition-colors"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Turnos aprobados</span>
            <Clock className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A]">
            {summary.approvedShifts}
          </p>
          <p className="mt-1 text-xs text-slate-500">Catálogo vigente</p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('configuracion')}
          className="col-span-2 md:col-span-1 text-left rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm hover:border-[#4F46E5] transition-colors"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Áreas activas</span>
            <Layers className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A]">
            {summary.areasCount}
          </p>
          <p className="mt-1 text-xs text-slate-500">Zona {branch.timezone}</p>
        </button>
      </div>
    </div>
  );
}
