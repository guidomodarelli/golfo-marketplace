"""Genera una presentación de ejemplo sobre un tema general: cuánto tarda la luz del Sol en llegar."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from spatial_deck import Slide, bars, distance, drawing, keep, layers, metric, stack, write  # noqa: E402

ACCENT = "#B4440C"


def sun(name, size):
    """El Sol, dibujado para esta charla. `name` distingue los degradados cuando aparece en varias láminas."""
    return drawing(
        f'<svg viewBox="0 0 200 200" width="{size}" height="{size}"><defs>'
        f'<radialGradient id="{name}-luz" cx=".38" cy=".34" r=".78"><stop offset="0" stop-color="#FFF6D6"/>'
        f'<stop offset=".45" stop-color="#FFC94A"/><stop offset="1" stop-color="#F07C12"/></radialGradient>'
        f'<radialGradient id="{name}-halo"><stop offset=".72" stop-color="#FFC94A" stop-opacity=".5"/>'
        f'<stop offset="1" stop-color="#FFC94A" stop-opacity="0"/></radialGradient></defs>'
        f'<circle cx="100" cy="100" r="100" fill="url(#{name}-halo)"/><circle cx="100" cy="100" r="80" fill="url(#{name}-luz)"/></svg>')


def earth(size):
    return drawing(f'<svg viewBox="0 0 20 20" width="{size}" height="{size}"><circle cx="10" cy="10" r="10" fill="#2B6CB0"/>'
                   '<path d="M4 6q4-3 6 0t-1 5-4 1zM12 11q4-2 6 0-1 5-5 6-2-3-1-6z" fill="#7BC47F"/></svg>')


SLIDES = [
    Slide("La luz que ves ya tiene ocho minutos", "Un viaje desde el Sol hasta tu ventana.",
          kicker="Apertura", tone="bold", art=keep("sol", sun("apertura", 660))),
    Slide("Mirar el Sol es mirar el pasado", "La distancia es tan grande que ni la luz llega al instante.",
          stack(distance(keep("sol", sun("distancia", 190)), earth(22), "150 millones de kilómetros"),
                metric("8,3 min", "tarda la luz en llegar a la Tierra", "Viaja a unos 300.000 kilómetros por segundo.")),
          "Distancia"),
    Slide("Cerca del Sol, minutos", "La Tierra es el tercer planeta. Marte espera cuatro minutos más.",
          bars([("Mercurio", 3.2), ("Venus", 6), ("Tierra", 8.3), ("Marte", 12.7)], unit="min", highlight=["Tierra"]),
          "Vecinos", "detail"),
    Slide("Desde lejos, somos vecinos del Sol", "Al sumar Júpiter y Neptuno, ocho minutos casi no se ven.",
          bars([("Tierra", 8.3), ("Marte", 12.7), ("Júpiter", 43.3), ("Neptuno", 250)], unit="min", highlight=["Tierra"]),
          "Escala", "return"),
    Slide("Lo más lento es salir", "La energía cruza cuatro zonas antes de volverse la luz que vemos.",
          layers([("Fotosfera", "La superficie visible, a unos 5.500 °C."),
                  ("Zona convectiva", "El gas caliente sube y el frío baja."),
                  ("Zona radiativa", "La energía rebota durante miles de años."),
                  ("Núcleo", "La fusión nace a unos 15 millones de grados.")]), "Origen"),
    Slide("Cada amanecer llega con demora", "Ocho minutos de viaje. Miles de años de espera.",
          kicker="Cierre", tone="bold", art=keep("sol", sun("cierre", 660))),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Archivo HTML que se genera.")
    print(write(parser.parse_args().output, SLIDES, brand="La luz del Sol", accent=ACCENT))


if __name__ == "__main__":
    main()
