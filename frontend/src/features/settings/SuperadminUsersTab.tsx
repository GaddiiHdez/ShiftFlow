import { useEffect, useState, type FormEvent } from 'react';
import { Loader2, Shield, UserCheck, UserPlus } from 'lucide-react';
import { ApiError, apiFetch } from '@/lib/api';
import type { AdminUser, BranchItem, BranchRole } from '@/types/api';

interface SuperadminUsersTabProps {
  branches: BranchItem[];
  currentUserId: string;
}

const ROLE_LABELS: Record<BranchRole, string> = {
  admin: 'Administrador',
  manager: 'Gerente',
  reader: 'Lector',
};

export function SuperadminUsersTab({
  branches,
  currentUserId,
}: SuperadminUsersTabProps) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingUserId, setEditingUserId] = useState<string | null>(null);
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [active, setActive] = useState(true);
  const [isSuperadmin, setIsSuperadmin] = useState(false);
  const [branchRoles, setBranchRoles] = useState<Record<string, BranchRole | ''>>({});
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  async function loadUsers() {
    setLoading(true);
    setError(null);
    try {
      const list = await apiFetch<AdminUser[]>('/admin/users');
      setUsers(list);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : 'No se pudo cargar el listado de usuarios.',
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadUsers();
  }, []);

  function resetForm() {
    setEditingUserId(null);
    setEmail('');
    setDisplayName('');
    setPassword('');
    setActive(true);
    setIsSuperadmin(false);
    setBranchRoles({});
  }

  function startEdit(u: AdminUser) {
    setEditingUserId(u.id);
    setEmail(u.email);
    setDisplayName(u.display_name);
    setPassword('');
    setActive(u.active);
    setIsSuperadmin(u.is_superadmin);
    const map: Record<string, BranchRole | ''> = {};
    for (const m of u.memberships) {
      if (m.branch_id) {
        map[m.branch_id] = m.role;
      }
    }
    setBranchRoles(map);
    setNotice(null);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setNotice(null);

    const assignments = Object.entries(branchRoles)
      .filter(([, role]) => role !== '')
      .map(([branch_id, role]) => ({ branch_id, role: role as BranchRole }));

    try {
      if (editingUserId) {
        const body: Record<string, unknown> = {
          email: email.trim().toLowerCase(),
          display_name: displayName.trim(),
          active,
          is_superadmin: isSuperadmin,
          branch_roles: isSuperadmin ? [] : assignments,
        };
        if (password.trim()) {
          body.password = password;
        }
        await apiFetch<AdminUser>(`/admin/users/${editingUserId}`, {
          method: 'PATCH',
          body: JSON.stringify(body),
        });
        setNotice({ ok: true, text: 'Usuario y roles actualizados.' });
      } else {
        await apiFetch<AdminUser>('/admin/users', {
          method: 'POST',
          body: JSON.stringify({
            email: email.trim().toLowerCase(),
            display_name: displayName.trim(),
            password,
            is_superadmin: isSuperadmin,
            branch_roles: isSuperadmin ? [] : assignments,
          }),
        });
        setNotice({ ok: true, text: 'Usuario creado correctamente.' });
      }
      resetForm();
      await loadUsers();
    } catch (err) {
      setNotice({
        ok: false,
        text:
          err instanceof ApiError
            ? err.detail
            : 'No se pudo guardar el usuario.',
      });
    } finally {
      setSubmitting(false);
    }
  }

  const isEditingSelf = editingUserId === currentUserId;

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-4"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-[#0F172A]">
              {editingUserId ? 'Editar usuario y roles' : 'Crear nuevo usuario'}
            </h3>
          </div>
          {editingUserId && (
            <button
              type="button"
              onClick={resetForm}
              className="text-xs text-slate-500 hover:text-slate-700"
            >
              Cancelar edición
            </button>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label
              htmlFor="admin-user-name"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Nombre completo
            </label>
            <input
              id="admin-user-name"
              type="text"
              required
              minLength={2}
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Nombre y apellido"
              className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
            />
          </div>
          <div>
            <label
              htmlFor="admin-user-email"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Correo electrónico
            </label>
            <input
              id="admin-user-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="usuario@empresa.com"
              className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
            />
          </div>
          <div>
            <label
              htmlFor="admin-user-password"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              {editingUserId
                ? 'Nueva contraseña (opcional, mín. 8 caracteres)'
                : 'Contraseña (mín. 8 caracteres)'}
            </label>
            <input
              id="admin-user-password"
              type="password"
              required={!editingUserId}
              minLength={password ? 8 : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm text-[#0F172A]"
            />
          </div>
          {editingUserId && (
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={active}
                  disabled={isEditingSelf}
                  onChange={(e) => setActive(e.target.checked)}
                />
                <span>
                  Cuenta activa {isEditingSelf ? '(no puedes desactivarte)' : ''}
                </span>
              </label>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-3">
          <label className="flex items-start gap-2.5 text-xs text-[#0F172A] cursor-pointer">
            <input
              type="checkbox"
              checked={isSuperadmin}
              disabled={isEditingSelf}
              onChange={(e) => setIsSuperadmin(e.target.checked)}
              className="mt-0.5"
            />
            <div>
              <span className="font-semibold">
                Superadmin (control total de empresa, sucursales y usuarios)
              </span>
              <p className="text-[11px] text-slate-500">
                Tiene acceso administrativo completo sobre todas las sucursales
                presentes y futuras.
              </p>
            </div>
          </label>

          {!isSuperadmin && branches.length > 0 && (
            <div className="space-y-2 pt-2 border-t border-[#E2E8F0]">
              <p className="text-[11px] font-semibold text-slate-700">
                Roles por sucursal
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {branches.map((b) => (
                  <div
                    key={b.id}
                    className="flex items-center justify-between gap-2 rounded-lg bg-white border border-[#E2E8F0] px-3 py-2"
                  >
                    <span className="text-xs font-medium text-[#0F172A] truncate">
                      {b.name}
                    </span>
                    <select
                      aria-label={`Rol en ${b.name}`}
                      value={branchRoles[b.id] ?? ''}
                      onChange={(e) =>
                        setBranchRoles((prev) => ({
                          ...prev,
                          [b.id]: e.target.value as BranchRole | '',
                        }))
                      }
                      className="rounded-lg border border-[#E2E8F0] px-2 py-1 text-xs bg-white"
                    >
                      <option value="">Sin acceso</option>
                      <option value="admin">Administrador</option>
                      <option value="manager">Gerente</option>
                      <option value="reader">Lector</option>
                    </select>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {notice && (
          <p
            className={`text-xs ${notice.ok ? 'text-emerald-700' : 'text-red-600'}`}
          >
            {notice.text}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center gap-2 rounded-xl bg-[#4F46E5] px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting && (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          )}
          <span>{editingUserId ? 'Guardar cambios' : 'Crear usuario'}</span>
        </button>
      </form>

      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <UserCheck className="h-4 w-4 text-[#4F46E5]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Usuarios registrados ({users.length})
          </h3>
        </div>

        {loading ? (
          <div className="h-24 rounded-lg bg-slate-100 animate-pulse" />
        ) : error ? (
          <p className="text-xs text-red-600">{error}</p>
        ) : (
          <div className="space-y-2">
            {users.map((u) => (
              <div
                key={u.id}
                className="rounded-xl border border-[#E2E8F0] p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-sm font-semibold text-[#0F172A]">
                      {u.display_name}
                    </span>
                    {u.is_superadmin && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-[#4F46E5]">
                        <Shield className="h-3 w-3" aria-hidden="true" />
                        Superadmin
                      </span>
                    )}
                    {!u.active && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-500">
                        Inactivo
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 truncate">{u.email}</p>
                  {!u.is_superadmin && (
                    <div className="flex flex-wrap gap-1 mt-1">
                      {u.memberships.map((m) => (
                        <span
                          key={m.id}
                          className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] text-slate-700"
                        >
                          {m.branch_name ?? 'Sucursal'}: {ROLE_LABELS[m.role]}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => startEdit(u)}
                  className="self-start sm:self-center rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shrink-0"
                >
                  Editar
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
