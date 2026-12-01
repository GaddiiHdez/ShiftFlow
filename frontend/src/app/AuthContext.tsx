import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import {
  apiFetch,
  isNativeMobile,
  setCsrfToken,
  setMobileSessionToken,
} from '@/lib/api';
import type { AuthUser, AuthorizedBranch } from '@/types/api';

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  selectedBranch: AuthorizedBranch | null;
  setSelectedBranchId: (branchId: string) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');

  const applyUser = useCallback((nextUser: AuthUser | null) => {
    setUser(nextUser);
    setCsrfToken(nextUser?.csrf_token ?? null);
    if (nextUser && nextUser.branches.length > 0) {
      setSelectedBranchId((prev) =>
        nextUser.branches.some((b) => b.branch_id === prev)
          ? prev
          : nextUser.branches[0].branch_id,
      );
    } else {
      setSelectedBranchId('');
    }
  }, []);

  const refreshSession = useCallback(async () => {
    setLoading(true);
    try {
      const me = await apiFetch<AuthUser>('/auth/me');
      applyUser(me);
    } catch {
      applyUser(null);
    } finally {
      setLoading(false);
    }
  }, [applyUser]);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const login = useCallback(
    async (email: string, password: string) => {
      const headers: Record<string, string> = {};
      if (isNativeMobile()) {
        headers['X-Client-Type'] = 'mobile';
      }
      const logged = await apiFetch<AuthUser>('/auth/login', {
        method: 'POST',
        headers,
        body: JSON.stringify({ email, password }),
      });
      if (logged.session_token) {
        setMobileSessionToken(logged.session_token);
      }
      applyUser(logged);
    },
    [applyUser],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch('/auth/logout', { method: 'POST' });
    } finally {
      setMobileSessionToken(null);
      applyUser(null);
    }
  }, [applyUser]);

  const selectedBranch =
    user?.branches.find((b) => b.branch_id === selectedBranchId) ??
    user?.branches[0] ??
    null;

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        selectedBranch,
        setSelectedBranchId,
        login,
        logout,
        refreshSession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth debe usarse dentro de AuthProvider.');
  }
  return ctx;
}
