import { expect, test } from '@playwright/test';

test.describe('ShiftFlow E2E Mobile-First (T26)', () => {
  test('flujo login -> generación -> edición inválida bloqueada -> publicación persistente -> caso imposible', async ({
    page,
  }) => {
    await page.goto('/');

    // 1. Login local
    await page.getByLabel('Correo electrónico').fill('admin@shiftflow.local');
    await page.getByLabel('Contraseña').fill('ShiftFlowDemo123!');
    await page.getByRole('button', { name: /Iniciar sesión/i }).click();

    await expect(page.getByLabel('Seleccionar sucursal')).toBeVisible({
      timeout: 15_000,
    });

    // 2. Seleccionar Sucursal Norte e ir al Planificador
    const branchSelect = page.getByLabel('Seleccionar sucursal');
    const norteOpt = await branchSelect
      .locator('option', { hasText: 'Sucursal Norte' })
      .getAttribute('value');
    expect(norteOpt).toBeTruthy();
    await branchSelect.selectOption(norteOpt!);

    await page
      .getByRole('navigation', { name: /Navegación inferior/i })
      .getByRole('button', { name: 'Planificador' })
      .click();

    // Usar una semana dedicada reproducible y esperar a que termine la carga
    const weekInput = page.locator('input[type="date"]').first();
    await weekInput.fill('2026-12-21');
    await expect(weekInput).toHaveValue('2026-12-21');
    await expect(
      page.getByText(/No hay horarios registrados para la semana del 2026-12-21/i).or(
        page.getByLabel('Versión de horario'),
      ),
    ).toBeVisible({ timeout: 10_000 });

    // Crear borrador para esa semana si no existe aún
    const createBtn = page.getByRole('button', {
      name: /Crear borrador semanal/i,
    });
    const genBtn = page.getByRole('button', { name: /^Generar$/i });
    await expect(createBtn.or(genBtn)).toBeVisible({ timeout: 10_000 });
    if (await createBtn.isVisible()) {
      await createBtn.click();
      await expect(genBtn).toBeVisible({ timeout: 10_000 });
    }

    // 3. Generar con CP-SAT real
    await genBtn.click();
    await expect(page.getByText(/Horario generado en estado óptimo/i)).toBeVisible({
      timeout: 25_000,
    });

    // 4. Edición manual inválida: cambiar N02 a Descanso -> debe bloquear publicación
    await page.getByTestId('day-card-N02').click();
    const dialog = page.getByRole('dialog', { name: /Editar asignación/i });
    await expect(dialog).toBeVisible();
    await dialog.locator('select').first().selectOption('REST');
    await dialog.getByRole('button', { name: /Guardar/i }).click();

    await expect(page.getByText(/error\(es\) bloqueantes/i)).toBeVisible({
      timeout: 10_000,
    });

    // Intentar publicar inválido debe fallar y mantener Borrador
    await page.getByRole('button', { name: /Publicar/i }).click();
    await page.getByRole('button', { name: /Confirmar publicación/i }).click();
    await expect(page.getByRole('alert')).toBeVisible({ timeout: 10_000 });

    // 5. Restaurar N02 a Trabajo 08:00-16:00 -> Validar -> Publicar
    await page.getByTestId('day-card-N02').click();
    const dialog2 = page.getByRole('dialog', { name: /Editar asignación/i });
    await dialog2.locator('select').first().selectOption('WORK');
    await dialog2.getByRole('button', { name: /Guardar/i }).click();

    await expect(page.getByText(/Horario válido \(listo para publicar\)/i)).toBeVisible({
      timeout: 10_000,
    });

    await page.getByRole('button', { name: /Publicar/i }).click();
    await page.getByRole('button', { name: /Confirmar publicación/i }).click();
    await expect(page.getByText(/Horario publicado correctamente/i)).toBeVisible({
      timeout: 10_000,
    });

    // 6. Recarga del navegador persiste sesión y estado Publicado
    await page.reload();
    await expect(page.getByLabel('Seleccionar sucursal')).toBeVisible({
      timeout: 15_000,
    });
    await page.getByLabel('Seleccionar sucursal').selectOption(norteOpt!);
    await page
      .getByRole('navigation', { name: /Navegación inferior/i })
      .getByRole('button', { name: 'Planificador' })
      .click();
    await page.locator('input[type="date"]').first().fill('2026-12-21');
    await expect(page.getByText('Publicado', { exact: true })).toBeVisible({
      timeout: 10_000,
    });

    // 7. Caso imposible en Sucursal Demo (2026-11-30) muestra diagnóstico real
    const demoOpt = await page
      .getByLabel('Seleccionar sucursal')
      .locator('option', { hasText: 'Sucursal Demo' })
      .getAttribute('value');
    expect(demoOpt).toBeTruthy();
    await page.getByLabel('Seleccionar sucursal').selectOption(demoOpt!);
    await page.locator('input[type="date"]').first().fill('2026-11-30');

    const createDemoBtn = page.getByRole('button', {
      name: /Crear borrador semanal/i,
    });
    const genDemoBtn = page.getByRole('button', { name: /^Generar$/i });
    await expect(createDemoBtn.or(genDemoBtn)).toBeVisible({ timeout: 10_000 });
    if (await createDemoBtn.isVisible()) {
      await createDemoBtn.click();
      await expect(genDemoBtn).toBeVisible({ timeout: 10_000 });
    }
    await genDemoBtn.click();
    await expect(page.getByText(/Diagnóstico de conflicto/i)).toBeVisible({
      timeout: 25_000,
    });
  });
});
