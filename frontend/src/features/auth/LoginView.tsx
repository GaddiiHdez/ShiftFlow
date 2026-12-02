import { useState, type FormEvent } from 'react';
import {
  CalendarClock,
  CheckCircle2,
  Loader2,
  Lock,
  Mail,
  Server,
} from 'lucide-react';
import { useAuth } from '@/app/AuthContext';
import {
  ApiError,
  checkServerHealth,
  getApiBaseUrl,
  normalizeApiBaseUrl,
  setApiBaseUrl,
} from '@/lib/api';

export function LoginView() {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [serverOpen, setServerOpen] = useState(false);
  const [serverUrl, setServerUrl] = useState(() => getApiBaseUrl());
  const [checkingServer, setCheckingServer] = useState(false);
  const [serverStatus, setServerStatus] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleTestServer() {
    setCheckingServer(true);
    setServerStatus(null);
    const normalized = normalizeApiBaseUrl(serverUrl);
    setServerUrl(normalized);
    setApiBaseUrl(normalized);
    try {
      const ok = await checkServerHealth(normalized);
      setServerStatus({
        ok,
        text: ok
          ? `Conectado a ${normalized}`
          : 'El servidor respondió con error.',
      });
    } catch {
      setServerStatus({
        ok: false,
        text: `No se pudo alcanzar ${normalized || 'el servidor'}.`,
      });
    } finally {
      setCheckingServer(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const normalized = normalizeApiBaseUrl(serverUrl);
    setServerUrl(normalized);
    setApiBaseUrl(normalized);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError(
          `No se pudo conectar con el servidor (${getApiBaseUrl()}). Verifica tu conexión y la URL del servidor.`,
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex flex-col justify-center px-4 py-8">
      <div className="mx-auto w-full max-w-sm rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-11 w-11 rounded-xl bg-[#4F46E5] text-white flex items-center justify-center shrink-0">
            <CalendarClock className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-[#0F172A]">ShiftFlow</h1>
            <p className="text-xs text-slate-500">
              Planificación laboral inteligente
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="block text-xs font-medium text-slate-700 mb-1.5"
            >
              Correo electrónico
            </label>
            <div className="relative">
              <Mail
                className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="gerente@shiftflow.local"
                className="w-full rounded-xl border border-[#E2E8F0] bg-white pl-9 pr-3 py-2.5 text-sm text-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#4F46E5]"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-xs font-medium text-slate-700 mb-1.5"
            >
              Contraseña
            </label>
            <div className="relative">
              <Lock
                className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-[#E2E8F0] bg-white pl-9 pr-3 py-2.5 text-sm text-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#4F46E5]"
              />
            </div>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setServerOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-500 hover:text-[#4F46E5]"
            >
              <Server className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{serverOpen ? 'Ocultar servidor' : 'Configurar servidor'}</span>
            </button>
            {serverOpen && (
              <div className="mt-2 space-y-2">
                <label
                  htmlFor="login-server"
                  className="block text-[11px] font-medium text-slate-600"
                >
                  URL del servidor Railway o local
                </label>
                <div className="flex gap-1.5">
                  <input
                    id="login-server"
                    type="url"
                    value={serverUrl}
                    onChange={(e) => setServerUrl(e.target.value)}
                    placeholder="https://tu-app.up.railway.app"
                    className="flex-1 min-w-0 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs font-mono text-[#0F172A]"
                  />
                  <button
                    type="button"
                    disabled={checkingServer}
                    onClick={() => void handleTestServer()}
                    className="rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-2 text-[11px] font-medium text-slate-700 hover:bg-slate-50 shrink-0"
                  >
                    {checkingServer ? 'Probando...' : 'Probar'}
                  </button>
                </div>
                {serverStatus && (
                  <p
                    className={`flex items-center gap-1 text-[11px] ${
                      serverStatus.ok ? 'text-emerald-700' : 'text-red-600'
                    }`}
                  >
                    {serverStatus.ok && (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    )}
                    <span>{serverStatus.text}</span>
                  </p>
                )}
              </div>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60 transition-colors"
          >
            {submitting && (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            )}
            <span>{submitting ? 'Iniciando sesión...' : 'Iniciar sesión'}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
