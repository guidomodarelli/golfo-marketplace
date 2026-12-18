"""Genera una demo técnica local con datos sintéticos y Python estándar."""
import argparse
import json
from pathlib import Path
import sys

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import deck_components as deck  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Carpeta donde se generan slides/ y titles.json.")
    output = parser.parse_args().output
    slides_dir = output / "slides"
    slides_dir.mkdir(parents=True, exist_ok=True)

    screenshot = deck.device_screenshot(
        SKILL_DIR / "assets" / "sample-screen.jpg",
        224,
        dots=[(1, 0.09, 0.07), (2, 0.88, 0.77)],
        caption="Captura de una pantalla sintética",
    )
    request = deck.request_panel(
        "POST", "https://reservas.example.invalid/v1/reservations",
        [("Content-Type", "application/json")],
        body=deck.pretty({"slot_id": "demo-10-30"}),
    )
    response = deck.response_panel(
        "201 Created", "Ejemplo sintético",
        deck.pretty({"reservation_id": "demo-42", "status": "confirmed"}),
        "contract",
    )
    slides = [
        ("Flujo", "Confirmación de reserva", "La opción elegida pasa por una comprobación antes de guardarse.",
         deck.flow_overview(
             [
                 deck.FlowStep("Listar horarios", "Agenda", "GET /v1/slots"),
                 deck.FlowStep("Confirmar horario", "Reservas", "POST /v1/reservations"),
             ],
             "¿Sigue disponible el horario?",
             [
                 deck.FlowOutcome("ok", "Disponible", "Se guarda la reserva.", "Reserva confirmada"),
                 deck.FlowOutcome("warn", "Ocupado", "Se pide elegir otro horario.", "Lista de horarios", is_new=True),
                 deck.FlowOutcome("bad", "Error", "Se informa el fallo temporal.", "Aviso de error"),
             ],
         )),
        ("Pantalla", "Controles de confirmación", "Los números unen cada control con su efecto.",
         deck.annotated_screen(
             screenshot,
             [
                 deck.ScreenControl(1, "Volver", "Regresa a la lista de horarios."),
                 deck.ScreenControl(2, "Confirmar", "Envía el horario elegido al servicio de reservas.", primary=True),
             ],
             context="Pantalla sintética para verificar la composición de una captura anotada.",
         )),
        ("HTTP", "Llamadas de la reserva", "Los ejemplos siguen un contrato ilustrativo.",
         deck.endpoint_map([
             deck.Endpoint("1", "Listar horarios", "GET", "/v1/slots", "Agenda", "contract"),
             deck.Endpoint("2", "Guardar la reserva", "POST", "/v1/reservations", "Reservas", "contract"),
         ])),
        ("HTTP", "Pedido y respuesta", "La reserva devuelve su identificador y estado.",
         deck.columns(
             deck.stack(
                 request,
                 deck.card("Entrada", deck.chips("Horario elegido", "JSON")),
                 title="Pedido", compact=True,
             ),
             deck.stack(
                 response,
                 deck.callout("Este contrato usa exclusivamente datos sintéticos.", warning=True),
                 title="Respuesta", compact=True,
             ),
         )),
        ("Datos", "De dónde sale cada dato", "Cada respuesta alimenta el pedido o la decisión siguiente.",
         deck.data_flow([
             deck.DataLink("date", "Fecha elegida en el calendario", "GET /v1/slots · query date"),
             deck.DataLink("slot_id", "GET /v1/slots · slots[].id del horario tocado", "POST /v1/reservations · body.slot_id"),
             deck.DataLink("reservation_id", "POST /v1/reservations · respuesta 201", "Pantalla de confirmación · enlace al detalle"),
             deck.DataLink("status", "POST /v1/reservations · respuesta 201", "Decisión de la pantalla",
                           "confirmed muestra «Reservado»; un 409 vuelve a la lista de horarios."),
         ])),
        ("Telemetría", "Eventos de la reserva", "El ejemplo muestra cuándo se emite cada track.",
         deck.telemetry_table([
             deck.Track("/demo/reservations", "Vista", "Al abrir los horarios."),
             deck.Track("/demo/reservations/confirm", "Evento", "Al confirmar el horario.", is_new=True),
         ])),
    ]
    deck.configure(len(slides), "", brand="RESERVAS DE EJEMPLO")
    for number, (kicker, title, lead, body) in enumerate(slides, 1):
        (slides_dir / f"slide-{number:02d}.html").write_text(
            deck.slide(number, kicker, title, lead, body, sources=[]), encoding="utf-8"
        )
    (output / "titles.json").write_text(
        json.dumps([title for _, title, _, _ in slides], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
