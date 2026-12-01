# Visión y requisitos
## Objetivo
Reducir la planificación manual semanal y demostrar que el horario cumple horas, disponibilidad, descansos, cobertura y restricciones. Usuario principal: gerente de sucursal; administradores configuran políticas; lectores consultan horarios publicados. MVP una organización con varias sucursales aisladas; no facturación SaaS.

## Requisitos funcionales
| ID | Requisito |
|---|---|
| RF01 | CRUD sucursales, áreas, puestos, empleados activos/inactivos, contrato, competencias y disponibilidad recurrente o fechada. |
| RF02 | Catálogo de turnos configurable con inicio, fin, duración computable, pausas, vigencia y clasificación derivada de política. |
| RF03 | Configurar apertura, cierre, necesidades mínimas y deseadas por área y segmento de 30 minutos, excepciones por fecha. |
| RF04 | Registrar ausencias, permisos, descansos solicitados y sus efectos en objetivo de horas; sin inferir pagos. |
| RF05 | Editor de reglas tipadas, ámbito, prioridad, fechas de vigencia, habilitación y mensajes legibles. |
| RF06 | Generar horarios semanales con CP-SAT, devolver estado real y métricas; si imposible, explicar conflicto sin inventar solución. |
| RF07 | Cuadrícula semanal editable, intercambio de turnos, asignación de área efectiva, bloqueos, validación inmediata y regeneración minimizando cambios. |
| RF08 | Asignar actividades a personal habilitado presente en intervalo; elaboración de masa a un general de apertura cada día, rotación preferente. |
| RF09 | Guardar borradores/versiones, publicar únicamente horarios válidos, duplicar semana con reglas vigentes; historial auditable. |
| RF10 | Exportar Excel con horarios, totales calculados, cobertura, actividades y advertencias; distinguir publicado y borrador. |
| RF11 | Panel de horas contratadas, programadas, justificadas, objetivo efectivo, diferencias y cobertura por área/día. |
| RF12 | Acceso por rol y sucursal, búsqueda, filtros, importación CSV con vista previa y errores por fila. |

## No funcionales
Accesibilidad WCAG 2.2 AA como objetivo; navegación por teclado, contraste, textos y símbolos además de colores. API validada y paginada; tiempo de solver configurable (30 s inicial), interfaz no bloqueante, cancelación y estados. Prueba de referencia: 18 empleados, 7 días, hasta 20 turnos, presupuesto 30 s en entorno local documentado (objetivo, no garantía). Evitar N+1, transacciones en publicación, auditoría sin información sensible, copias de seguridad documentadas. Exportación Excel segura frente a inyección de fórmulas. Diseño responsive: tabla desplazable en móvil, lista por día alternativa.

## Fuera de alcance MVP
Nómina, asistencia biométrica, pronóstico de ventas, notificaciones automáticas, aplicación móvil nativa, facturación, IA generativa, integración con sistemas externos. Futuro asistente convierte lenguaje natural en reglas validadas y exige confirmación humana.
