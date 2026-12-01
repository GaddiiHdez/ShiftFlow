import { useEffect, useState } from 'react';
import { AlertTriangle, ShieldCheck } from 'lucide-react';
import { apiFetch, formatMinutesAsTime } from '@/lib/api';
import type { AuthorizedBranch, BranchPolicy } from '@/types/api';

export function SettingsView({ branch }: { branch: AuthorizedBranch }) {
  const [policy, setPolicy] = useState<BranchPolicy | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await apiFetch<BranchPolicy>(
          `/branches/${branch.branch_id}/policy`,
        );
        if (active) setPolicy(res);
      } catch {
        if (active) setError('No se pudo cargar la política de la sucursal.');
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
      <div className="h-40 rounded-xl bg-white border border-[#E2E8F0] animate-pulse" />
    );
  }

  if (error || !policy) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error ?? 'Política no encontrada.'}
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-2xl">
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

      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              {branch.name}
            </h2>
            <p className="text-xs text-slate-500">
              Política v{policy.version} · Vigente desde {policy.effective_from}
            </p>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-[#4F46E5]">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            {branch.role}
          </span>
        </div>

        <dl className="grid grid-cols-2 gap-3 text-sm pt-2 border-t border-[#E2E8F0]">
          <div>
            <dt className="text-xs text-slate-500">Zona horaria</dt>
            <dd className="font-medium text-[#0F172A]">{branch.timezone}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Periodo diurno</dt>
            <dd className="font-medium text-[#0F172A]">
              {formatMinutesAsTime(policy.config.day_start)} –{' '}
              {formatMinutesAsTime(policy.config.night_start)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Límite diurno / mixto / nocturno</dt>
            <dd className="font-medium text-[#0F172A]">
              {policy.config.limits.day} / {policy.config.limits.mixed} /{' '}
              {policy.config.limits.night} min
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Descanso mínimo interjornada</dt>
            <dd className="font-medium text-[#0F172A]">
              {policy.config.minimum_rest_between_minutes} min (
              {policy.config.minimum_rest_between_minutes / 60} h)
            </dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
