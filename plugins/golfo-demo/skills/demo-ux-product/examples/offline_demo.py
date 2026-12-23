"""Genera la demo de una app Android: tablero de casos, dos que salen bien, dos que fallan y cierre. Todo es sintético."""
import argparse
from pathlib import Path
import sys

EXAMPLES = Path(__file__).resolve().parent
sys.path.insert(0, str(EXAMPLES.parent / "scripts"))
from product_slides import render  # noqa: E402

SOURCE = {"es": "Pantalla sintética · Android 2.8.0", "pt-BR": "Tela sintética · Android 2.8.0"}


def scene(kind, image, spanish, portuguese, **options):
    """Una pantalla de la app con su texto en los dos idiomas: (título, explicación, alternativa[, qué puede hacer])."""
    slide = {"kind": kind, "image": str(EXAMPLES / f"{image}.jpg"), **options}
    for language, copy in (("es", spanish), ("pt-BR", portuguese)):
        slide[language] = dict(zip(("title", "body", "alt", "action"), copy), source=SOURCE[language])
    return slide


def tap(target, spanish, portuguese):
    """El toque que lleva de la pantalla inicial a su resultado."""
    return [{"target": target, "es": spanish, "pt-BR": portuguese, "point": [0.7, 0.905]}]


SLIDES = [
    {
        "kind": "intro",
        "es": {"title": "¿Salió o no salió?", "body": "Hoy, después de tocar Enviar, la persona queda con la duda. Ahora cada intento termina con una respuesta."},
        "pt-BR": {"title": "Foi ou não foi?", "body": "Hoje, depois de tocar em Enviar, a pessoa fica na dúvida. Agora cada tentativa termina com uma resposta."},
    },
    {
        "kind": "cases",
        "es": {"title": "Qué vas a ver", "body": "Dos envíos que salen bien y dos que fallan. Primero, qué esperar de cada uno. Después, la app en el emulador."},
        "pt-BR": {"title": "O que você vai ver", "body": "Dois envios que dão certo e dois que falham. Primeiro, o que esperar de cada um. Depois, o app no emulador."},
    },
    scene("step", "enviar-ahora",
          ("Envía $ 5.000 a Ana", "Tiene saldo y conexión. Toca Enviar.", "Formulario para enviar $ 5.000 a Ana Ríos"),
          ("Envia $ 5.000 para Ana", "Tem saldo e conexão. Toca em Enviar.", "Formulário para enviar $ 5.000 para Ana Ríos"),
          choices=tap(4, "Tocar Enviar", "Tocar em Enviar")),
    scene("success", "envio-hecho",
          ("Sabe que llegó", "Ve el monto, la hora y el comprobante.", "Confirmación de $ 5.000 enviados", "Puede compartir el comprobante."),
          ("Sabe que chegou", "Vê o valor, a hora e o comprovante.", "Confirmação de $ 5.000 enviados", "Pode compartilhar o comprovante."),
          mode="live"),
    scene("step", "enviar-manana",
          ("Lo deja para mañana", "Elige la fecha antes de confirmar.", "Formulario para programar $ 12.000 para mañana"),
          ("Deixa para amanhã", "Escolhe a data antes de confirmar.", "Formulário para agendar $ 12.000 para amanhã"),
          choices=tap(6, "Tocar Programar", "Tocar em Programar")),
    scene("success", "envio-programado",
          ("Queda programado", "Ve cuándo sale y a quién.", "Aviso de envío programado para mañana a las 9", "Puede cancelarlo hasta las 9."),
          ("Fica agendado", "Vê quando sai e para quem.", "Aviso de envio agendado para amanhã às 9", "Pode cancelar até as 9."),
          mode="live"),
    scene("step", "enviar-de-mas",
          ("Pide más de lo que tiene", "Escribe $ 90.000 y su saldo es de $ 48.200.", "Formulario para enviar $ 90.000 con saldo de $ 48.200"),
          ("Pede mais do que tem", "Digita $ 90.000 e o saldo é de $ 48.200.", "Formulário para enviar $ 90.000 com saldo de $ 48.200"),
          choices=tap(8, "Tocar Enviar", "Tocar em Enviar")),
    scene("error", "sin-saldo",
          ("Le falta saldo", "Ve que no se envió nada y cuánto le falta.", "Aviso de saldo insuficiente", "Puede cambiar el monto o ingresar dinero."),
          ("Falta saldo", "Vê que nada foi enviado e quanto falta.", "Aviso de saldo insuficiente", "Pode mudar o valor ou depositar."),
          mode="simulated"),
    scene("step", "enviar-sin-red",
          ("Se corta la conexión", "Toca Enviar justo cuando pierde la señal.", "Formulario para enviar $ 5.000 sin conexión"),
          ("A conexão cai", "Toca em Enviar bem quando perde o sinal.", "Formulário para enviar $ 5.000 sem conexão"),
          choices=tap(10, "Tocar Enviar", "Tocar em Enviar")),
    scene("error", "sin-conexion",
          ("No salió, y lo sabe", "Ve que el dinero sigue en su cuenta.", "Aviso de envío no realizado por falta de conexión", "Puede reintentar sin miedo a pagar dos veces."),
          ("Não foi, e ela sabe", "Vê que o dinheiro continua na conta.", "Aviso de envio não realizado por falta de conexão", "Pode tentar de novo sem medo de pagar duas vezes."),
          mode="recorded"),
    {
        "kind": "closing",
        "es": {"title": "Ahora, en el emulador", "body": "En cada envío, fijate si queda claro qué pasó con el dinero."},
        "pt-BR": {"title": "Agora, no emulador", "body": "Em cada envio, veja se fica claro o que aconteceu com o dinheiro."},
    },
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Archivo HTML que se genera.")
    output = parser.parse_args().output
    output.write_text(render(SLIDES, brand="Envíos", accent="#3447B5"), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
