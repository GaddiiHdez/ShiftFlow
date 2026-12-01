# Pruebas y aceptación
Implementar pytest unitario/integración (Postgres real para integración), Vitest + Testing Library, Playwright E2E. No sustituir con screenshots. Fixtures sintéticos y pequeños casos deterministas; comprobar propiedades, no una única distribución arbitraria.

| ID | Prueba | Resultado exigido |
|---|---|---|
| T01 | 08–16, 13–20:30, 15:30–23, 16–23, 17–00 | 480/450/450/420/420 minutos y D/M/M/N/N |
| T02 | 16–23:30 y política demo | rechazo: nocturno excede 420 |
| T03 | TC 3D+2M+1N | exactamente 2760 min, 6 días y 1 descanso |
| T04 | TC 2D+4M / 4D+2N | 2760; rechazar si regla 3/2/1 activa |
| T05 | TP 2D+1N y solo vie/sáb/dom | 1380, no asignar otros días |
| T06 | Ausencia completa | cero horas programadas, contrato original intacto, estados correctos |
| T07 | Ausencia parcial | objetivo explícitamente ajustado; detectar si no es alcanzable |
| T08 | Viernes TP solo nocturno y sábado apertura | cumple ambos o infeasible si descanso mínimo incompatible |
| T09 | Cobertura 08–23 y 08–24 | sin huecos en áreas requeridas; detectar hueco de 15 min |
| T10 | Gerente asignado a promotoría | no cuenta simultáneamente como gerente; detectar déficit |
| T11 | Promotoría desde 10 | sin inicio anterior; respaldo habilitado si falta titular |
| T12 | Incompatibilidad dura | cero intersección, incluso medianoche; 08–16 y 16–23 no coinciden |
| T13 | Incompatibilidad blanda | penalizar minutos y reportar cada coincidencia |
| T14 | Masa diaria | un general de apertura capacitado; tarea exclusiva sin doble cobertura indebida |
| T15 | Bloqueo parcial | asignación exacta permanece; minimizar cambios; bloqueos imposibles reportados |
| T16 | Turno termina 00 | duración positiva, fin día siguiente, sin doble conteo |
| T17 | Pausa no pagada | resta minutos computables; pausa fuera de puesto resta cobertura aunque pagada |
| T18 | Modelo imposible | INFEASIBLE, diagnóstico, no publicar ni aplicar solución inventada |
| T19 | Timeout sin solución | UNKNOWN, no etiquetar imposible; FEASIBLE si hay solución validada |
| T20 | Edición manual inválida | errores inmediatos, persistir borrador, bloquear publicación |
| T21 | Acceso sucursal ajena | 403 o 404, sin fuga; lector no muta |
| T22 | Revisión concurrente | 409; no sobrescribir cambios; job obsoleto no autoaplica |
| T23 | Publicación | transacción, snapshot inmutable, auditoría, historial |
| T24 | Excel | abrir con openpyxl; columnas correctas, minutos coherentes, fórmula segura; nombre =1+1 tratado como texto |
| T25 | Caso histórico | detectar miércoles sin gerente de apertura y otros errores reales; no confiar en los totales guardados |
| T26 | Interfaz | flujo login a publicación válido, recarga persiste, edición inválida bloqueada, teclado usable |
| T27 | Semana limítrofe | descanso real y solapamiento con turno previo/siguiente; advertir si faltan datos |
| T28 | Cambio horario especial | excepción por fecha y validación sin afectar otras semanas |

## Caso positivo pequeño
Crear fixture de un día con 3 empleados habilitados, turnos 08–16, 13–20:30, 16–23, cobertura mínima general 1 entre 08–23 y objetivos respectivos 480/450/420; desactivar reglas semanales no aplicables mediante configuración de horizonte de prueba. Validar cobertura continua y masa si duración configurada y cobertura restante suficiente. Crear también semana completa factible independiente para E2E (p.ej. una sola área, 7 empleados TC con descansos escalonados y suficientes turnos, validar antes de usar). No prometer factibilidad de la plantilla real sin solver.

## Puertas de calidad
`pytest`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`, `npx playwright test`, migración desde BD vacía, seed idempotente, Compose healthchecks. Adaptar comandos a manifests y documentar salidas reales. Reportar cobertura de pruebas de dominio, sin inventar porcentaje. No declarar MVP terminado con fallas críticas, datos mock en flujo principal o publicación sin validador.
