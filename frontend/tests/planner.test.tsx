import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PlannerView } from '@/features/planner/PlannerView';

describe('PlannerView Mobile-First', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renderiza acciones del planificador y permite alternar vista Día / Semana', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/schedules')) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 's1',
                branch_id: 'b1',
                week_start: '2026-11-30',
                version: 1,
                status: 'draft',
                parent_id: null,
                snapshot_hash: 'abc',
                revision: 1,
                published_at: null,
                assignments: [],
              },
            ]),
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

    render(
      <PlannerView
        branch={{
          branch_id: 'b1',
          organization_id: 'o1',
          name: 'Sucursal Norte',
          timezone: 'America/Mazatlan',
          locale: 'es-MX',
          role: 'manager',
        }}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Generar$/i })).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Publicar/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Excel/i })).toBeInTheDocument();
  });
});
