import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '@/app/App';
import { normalizeApiBaseUrl } from '@/lib/api';

describe('App Fase 1 Mobile-First', () => {
  it('normaliza URLs de Railway agregando /api/v1 automáticamente', () => {
    expect(normalizeApiBaseUrl('https://shiftflow.up.railway.app/')).toBe(
      'https://shiftflow.up.railway.app/api/v1',
    );
    expect(normalizeApiBaseUrl('https://shiftflow.up.railway.app/api/v1')).toBe(
      'https://shiftflow.up.railway.app/api/v1',
    );
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('muestra la pantalla de login cuando no hay sesión activa', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Sesión no iniciada' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    render(<App />);
    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: /Iniciar sesión/i }),
      ).toBeInTheDocument();
    });
    expect(screen.queryByText(/Configurar servidor/i)).not.toBeInTheDocument();
  });

  it('muestra la sucursal y navegación principal al iniciar con sesión válida', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'u1',
              email: 'gerente@shiftflow.local',
              display_name: 'Gerente Demo',
              csrf_token: 'tok',
              branches: [
                {
                  branch_id: 'b1',
                  organization_id: 'o1',
                  name: 'Sucursal Demo',
                  timezone: 'America/Mazatlan',
                  locale: 'es-MX',
                  role: 'manager',
                },
              ],
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.includes('/employees')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ items: [], total: 0, limit: 200, offset: 0 }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.includes('/areas') || url.includes('/shift-templates')) {
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      }
      if (url.includes('/policy')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'p1',
              branch_id: 'b1',
              version: 1,
              effective_from: '2026-11-30',
              review_required: true,
              config: {
                day_start: 360,
                night_start: 1200,
                night_threshold_minutes: 210,
                limits: { day: 480, mixed: 450, night: 420 },
                minimum_rest_between_minutes: 480,
              },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('Sucursal Demo')).toBeInTheDocument();
    });
    expect(screen.getAllByText('Colaboradores').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Turnos').length).toBeGreaterThan(0);
  });

  it('muestra opciones de empresa, usuarios y servidor solo en la sesión superadmin', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'admin-1',
              email: 'admin@empresa.com',
              display_name: 'Superadmin',
              csrf_token: 'tok',
              is_superadmin: true,
              organization_id: 'o1',
              organization_name: 'Empresa Personalizada',
              organization_subtitle: 'Matriz MX',
              organization_brand_color: '#0F766E',
              branches: [
                {
                  branch_id: 'b1',
                  organization_id: 'o1',
                  name: 'Sucursal Norte',
                  timezone: 'America/Mazatlan',
                  locale: 'es-MX',
                  role: 'admin',
                },
              ],
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.endsWith('/branches')) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 'b1',
                organization_id: 'o1',
                name: 'Sucursal Norte',
                timezone: 'America/Mazatlan',
                locale: 'es-MX',
                active: true,
                role: 'admin',
              },
            ]),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.endsWith('/organization')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'o1',
              name: 'Empresa Personalizada',
              subtitle: 'Matriz MX',
              brand_color: '#0F766E',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.endsWith('/admin/users')) {
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        );
      }
      if (url.includes('/policy')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'p1',
              branch_id: 'b1',
              version: 1,
              effective_from: '2026-12-01',
              review_required: false,
              config: {
                day_start: 360,
                night_start: 1200,
                night_threshold_minutes: 210,
                limits: { day: 480, mixed: 450, night: 420 },
                minimum_rest_between_minutes: 480,
              },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      if (url.includes('/employees')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ items: [], total: 0, limit: 200, offset: 0 }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          ),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      );
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('Empresa Personalizada')).toBeInTheDocument();
    });
    const settingsBtns = screen.getAllByRole('button', {
      name: /Configuración/i,
    });
    fireEvent.click(settingsBtns[0]);
    await waitFor(() => {
      expect(
        screen.getByRole('tab', { name: /Empresa y sucursales/i }),
      ).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('tab', { name: /Empresa y sucursales/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/Servidor de backend \(avanzado\)/i),
      ).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('tab', { name: /Usuarios y roles/i }));
    await waitFor(() => {
      expect(screen.getByText(/Crear nuevo usuario/i)).toBeInTheDocument();
    });
  });
});
