# Manual Breve del Gerente — ShiftFlow

Esta guía resume el flujo semanal recomendado desde teléfono o computadora.

## 1. Preparar la semana
1. Inicia sesión con tu cuenta de gerente y verifica en el selector superior que estás en la sucursal correcta.
2. En **Colaboradores**, confirma quiénes están activos, sus áreas elegibles, habilidades (ej. `dough` para masa) y días disponibles.
3. En **Incidencias**, registra descansos solicitados, vacaciones, permisos o incapacidades antes de generar el horario.
4. En **Cobertura** y **Reglas**, revisa mínimos por área/día (y cualquier fecha excepcional).

## 2. Generar y ajustar el horario
1. Entra a **Planificador** y elige la fecha de inicio de semana (lunes).
2. Pulsa **Crear borrador semanal** y luego **Generar**.
   - El motor **CP-SAT** buscará la mejor solución respetando todas las reglas obligatorias.
   - Si el estado es **Óptimo**, todas las preferencias también se optimizaron; si es **Factible**, cumple todas las reglas obligatorias dentro del límite de tiempo.
   - Si el escenario es **Imposible (`INFEASIBLE`)**, el sistema **no inventará un horario**: mostrará el diagnóstico indicando qué regla, día o cobertura bloquea la solución y conservará tu borrador previo.
3. En la vista **Día** (ideal para móvil) o **Semana**, toca cualquier celda para:
   - Cambiar entre `Trabajo`, `Descanso`, `Ausencia aprobada` o `Sin programar`.
   - Elegir plantilla de turno y área efectiva.
   - Activar **Bloquear en regeneración parcial** (`🔒`) en las celdas que no deseas que el motor mueva al pulsar **Regenerar parcial**.

## 3. Validar, publicar y exportar
1. Pulsa **Validar** para revisar conflictos bloqueantes (rojo) o advertencias (ámbar). Toca cualquier error para ir directo al día afectado.
2. Cuando el validador indique **Horario válido**, pulsa **Publicar** y confirma.
   - Un horario publicado es **inmutable** (los lectores solo ven versiones publicadas). Si necesitas corregirlo después, usa **Clonar** o **Historial → Restaurar borrador** para crear una nueva versión editable.
3. Pulsa **Excel** para descargar el libro `.xlsx` con hojas de *Horario*, *Cobertura*, *Actividades* y *Validación* (distinguiendo claramente si es `BORRADOR` o `PUBLICADO`).
