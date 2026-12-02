import { useState } from 'react';
import {
  Building2,
  CalendarDays,
  CheckSquare,
  ClipboardList,
  Clock,
  History,
  Home,
  Layers,
  Loader2,
  LogOut,
  Menu,
  Settings,
  ShieldAlert,
  Users,
  X,
} from 'lucide-react';
import { AuthProvider, useAuth } from '@/app/AuthContext';
import { AbsencesView } from '@/features/absences/AbsencesView';
import { LoginView } from '@/features/auth/LoginView';
import { CoverageView } from '@/features/coverage/CoverageView';
import { DashboardView } from '@/features/dashboard/DashboardView';
import { EmployeesView } from '@/features/employees/EmployeesView';
import { HistoryView } from '@/features/history/HistoryView';
import { PlannerView } from '@/features/planner/PlannerView';
import { RulesView } from '@/features/rules/RulesView';
import { SettingsView } from '@/features/settings/SettingsView';
import { ShiftTemplatesView } from '@/features/shifts/ShiftTemplatesView';
import { TasksView } from '@/features/tasks/TasksView';
import { cn } from '@/lib/utils';

type NavKey =
  | 'inicio'
  | 'planificador'
  | 'colaboradores'
  | 'turnos'
  | 'cobertura'
  | 'reglas'
  | 'incidencias'
  | 'actividades'
  | 'historial'
  | 'configuracion';

interface NavItem {
  key: NavKey;
  label: string;
  icon: typeof Home;
}

const PRIMARY_TABS: NavItem[] = [
  { key: 'inicio', label: 'Inicio', icon: Home },
  { key: 'planificador', label: 'Planificador', icon: CalendarDays },
  { key: 'colaboradores', label: 'Colaboradores', icon: Users },
  { key: 'turnos', label: 'Turnos', icon: Clock },
];

const SECONDARY_ITEMS: NavItem[] = [
  { key: 'cobertura', label: 'Cobertura', icon: Layers },
  { key: 'reglas', label: 'Reglas', icon: ShieldAlert },
  { key: 'incidencias', label: 'Incidencias', icon: ClipboardList },
  { key: 'actividades', label: 'Actividades', icon: CheckSquare },
  { key: 'historial', label: 'Historial', icon: History },
  { key: 'configuracion', label: 'Configuración', icon: Settings },
];

function AuthenticatedShell() {
  const { user, loading, selectedBranch, setSelectedBranchId, logout } =
    useAuth();
  const [activeTab, setActiveTab] = useState<NavKey>('inicio');
  const [drawerOpen, setDrawerOpen] = useState(false);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center gap-2 text-sm text-slate-600">
        <Loader2 className="h-5 w-5 animate-spin text-[#4F46E5]" aria-hidden="true" />
        <span>Cargando sesión...</span>
      </div>
    );
  }

  if (!user) {
    return <LoginView />;
  }

  const allItems = [...PRIMARY_TABS, ...SECONDARY_ITEMS];
  const currentItem =
    allItems.find((item) => item.key === activeTab) ?? PRIMARY_TABS[0];

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#0F172A] flex flex-col md:flex-row">
      {/* Barra lateral en escritorio */}
      <aside className="hidden md:flex md:w-64 md:flex-col border-r border-[#E2E8F0] bg-white">
        <div className="px-5 py-4 border-b border-[#E2E8F0] flex items-center gap-2.5">
          <span
            className="h-3 w-3 rounded-full shrink-0"
            style={{
              backgroundColor: user.organization_brand_color || '#4F46E5',
            }}
            aria-hidden="true"
          />
          <div className="min-w-0">
            <span className="block text-base font-semibold tracking-tight text-[#0F172A] truncate">
              {user.organization_name || 'ShiftFlow'}
            </span>
            <p className="text-xs text-slate-500 truncate">
              {user.organization_subtitle || 'Planificación laboral'}
            </p>
          </div>
        </div>
        <nav aria-label="Navegación principal" className="flex-1 p-3 space-y-1 overflow-y-auto">
          {allItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setActiveTab(item.key)}
                className={cn(
                  'w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors',
                  active
                    ? 'bg-[#4F46E5] text-white'
                    : 'text-slate-700 hover:bg-slate-100',
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="p-3 border-t border-[#E2E8F0] flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs font-semibold truncate">{user.display_name}</p>
            <p className="text-[11px] text-slate-500 truncate">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            aria-label="Cerrar sesión"
            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-[#0F172A]"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </aside>

      {/* Contenedor principal Mobile-First */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-2 bg-white border-b border-[#E2E8F0] px-4 py-3">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Abrir menú"
              className="md:hidden p-2 -ml-2 rounded-lg text-slate-700 hover:bg-slate-100"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base font-semibold leading-tight truncate">
                {currentItem.label}
              </h1>
              <p className="text-[11px] text-slate-500 truncate">
                {user.is_superadmin
                  ? 'superadmin'
                  : selectedBranch
                    ? selectedBranch.role
                    : 'Sin sucursal'}
              </p>
            </div>
          </div>

          {user.branches.length > 0 && (
            <div className="flex items-center gap-1.5 min-w-0">
              <Building2
                className="h-4 w-4 text-slate-400 shrink-0 hidden sm:block"
                aria-hidden="true"
              />
              <select
                aria-label="Seleccionar sucursal"
                value={selectedBranch?.branch_id ?? ''}
                onChange={(e) => setSelectedBranchId(e.target.value)}
                className="max-w-[165px] sm:max-w-xs truncate rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium text-[#0F172A]"
              >
                {user.branches.map((b) => (
                  <option key={b.branch_id} value={b.branch_id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </header>

        {/* Drawer móvil */}
        {drawerOpen && (
          <div
            className="fixed inset-0 z-40 md:hidden flex"
            role="dialog"
            aria-modal="true"
            aria-label="Menú de navegación"
          >
            <div
              className="fixed inset-0 bg-slate-900/40"
              onClick={() => setDrawerOpen(false)}
            />
            <div className="relative z-50 w-72 max-w-[85vw] bg-white h-full border-r border-[#E2E8F0] flex flex-col p-4">
              <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0]">
                <div className="min-w-0">
                  <span className="text-base font-semibold truncate block">
                    {user.organization_name || 'ShiftFlow'}
                  </span>
                  <p className="text-xs text-slate-500 truncate">
                    {user.display_name}
                    {user.is_superadmin ? ' · Superadmin' : ''}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Cerrar menú"
                  className="p-2 rounded-lg text-slate-600 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>
              <nav className="mt-3 flex-1 space-y-1 overflow-y-auto">
                {allItems.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => {
                        setActiveTab(item.key);
                        setDrawerOpen(false);
                      }}
                      className={cn(
                        'w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium',
                        active
                          ? 'bg-[#4F46E5] text-white'
                          : 'text-slate-700 hover:bg-slate-100',
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </nav>
              <button
                type="button"
                onClick={() => {
                  setDrawerOpen(false);
                  void logout();
                }}
                className="flex items-center gap-2 px-3 py-2.5 rounded-lg text-sm font-medium text-red-600 hover:bg-red-50"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Cerrar sesión</span>
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 p-4 pb-24 md:p-6">
          {!selectedBranch &&
          !(activeTab === 'configuracion' && user.is_superadmin) ? (
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-sm text-slate-600">
              Tu cuenta aún no tiene sucursales asignadas.
            </div>
          ) : activeTab === 'configuracion' ? (
            <SettingsView branch={selectedBranch} />
          ) : !selectedBranch ? null : activeTab === 'inicio' ? (
            <DashboardView
              branch={selectedBranch}
              onNavigate={(tab) => setActiveTab(tab)}
            />
          ) : activeTab === 'planificador' ? (
            <PlannerView branch={selectedBranch} />
          ) : activeTab === 'colaboradores' ? (
            <EmployeesView branch={selectedBranch} />
          ) : activeTab === 'turnos' ? (
            <ShiftTemplatesView branch={selectedBranch} />
          ) : activeTab === 'cobertura' ? (
            <CoverageView branch={selectedBranch} />
          ) : activeTab === 'reglas' ? (
            <RulesView branch={selectedBranch} />
          ) : activeTab === 'incidencias' ? (
            <AbsencesView branch={selectedBranch} />
          ) : activeTab === 'actividades' ? (
            <TasksView branch={selectedBranch} />
          ) : (
            <HistoryView branch={selectedBranch} />
          )}
        </main>

        {/* Navegación inferior fija en móvil */}
        <nav
          aria-label="Navegación inferior"
          className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-[#E2E8F0] grid grid-cols-4 pb-[env(safe-area-inset-bottom)]"
        >
          {PRIMARY_TABS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setActiveTab(item.key)}
                className={cn(
                  'flex flex-col items-center justify-center gap-1 py-2.5 text-[11px] font-medium',
                  active ? 'text-[#4F46E5]' : 'text-slate-600',
                )}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </div>
  );
}

export function App() {
  return (
    <AuthProvider>
      <AuthenticatedShell />
    </AuthProvider>
  );
}

export default App;
