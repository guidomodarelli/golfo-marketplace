# Plan de demo: Confirmar un horario de reserva

Copiá este archivo, reemplazá cada valor y verificalo con `python3 -B -I scripts/check_demo_plan.py <plan.md>`.
Los datos de este ejemplo son sintéticos.

## Ficha

| Campo | Valor |
|---|---|
| Objetivo | UX y Producto deciden si el aviso de horario ocupado queda como está; la persona ve la reserva confirmada. |
| Operación | Opera Ana desde la lista de horarios; 3 minutos. |
| Build y ambiente | Build 1.4.2 (abc1234) contra el ambiente de test, región sur. |
| Cuenta de prueba | demo-reservas-01, rol cliente, un turno libre el jueves 10:30; se repone con el seed de turnos. |
| Permisos | Rol cliente con demo-reservas-01 en test: inicia sesión y confirma turnos, sin acceso a la agenda del local; comprobado el 2026-12-10. |
| Evidencia | Ensayo del 2026-12-10 sobre el build 1.4.2; grabación anterior del aviso del 2026-12-08. |
| Contingencia | Si falla la confirmación, cuenta demo-reservas-02 preparada o la grabación del 2026-12-08. |

## Recorridos

Estados válidos: `verificado en prueba`, `fixture aislado`, `evidencia previa` o `pendiente`.
La evidencia de un `fixture aislado` lleva `Simula: …; Cubre: …; Aislamiento: …`; sin esos datos queda fuera de «En vivo».

| Recorrido | Estado | Evidencia | Contingencia |
|---|---|---|---|
| Confirmar un horario libre | verificado en prueba | Ensayo 2026-12-10, build 1.4.2 | Cuenta demo-reservas-02 |
| Aviso de notificación enviada | fixture aislado | Simula: servicio de notificaciones; Cubre: demo-reservas-01, reserva confirmada; Aislamiento: ensayo 2026-12-10, demo-reservas-02 siguió recibiendo el servicio real | Grabación 2026-12-08, build 1.4.1 |
| Horario ocupado | evidencia previa | Grabación 2026-12-08, build 1.4.1 | Explicar el comportamiento esperado |
| Cancelar la reserva | pendiente | Sin ensayo todavía | |

## Casos

Los casos de éxito y de error que verá la audiencia. Se muestran al abrir la demo para fijar expectativas.
Cada caso nombra el recorrido de la tabla anterior que lo respalda: su estado dice si sale en vivo, con evidencia previa o queda pendiente.

| Caso | Resultado | Recorrido |
|---|---|---|
| Reserva confirmada de un horario libre | éxito | Confirmar un horario libre |
| Aviso de notificación enviada | éxito | Aviso de notificación enviada |
| Horario ocupado: la persona elige otro | error | Horario ocupado |
| Cancelación de la reserva | éxito | Cancelar la reserva |

## Guion

| Momento | Qué mostrar | Tiempo |
|---|---|---|
| Apertura | Presentar el problema de los horarios ocupados. Enumerar los casos de éxito y de error, cómo se muestran y qué verá la persona. | 45 s |
| Recorrido principal | Elegir el jueves 10:30, confirmar y ver «Reservado». | 90 s |
| Salida alternativa | El aviso de horario ocupado desde la grabación identificada. | 30 s |
| Cierre | Lo observado, lo pendiente (cancelar) y la decisión sobre el aviso. | 15 s |
