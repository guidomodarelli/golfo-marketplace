"""Un campo de cada tipo para el auditor. `beside` dibuja la pista al lado de la pregunta, como no debe ser."""
import sys

from cli_prompts import Choice, Other, PromptSession
from cli_prompts.terminal_controls import Prompt, TextPrompt
from cli_prompts.terminal_ui import Field, Inline, Question
import cli_prompts.prompts as prompts


def beside(message, value, footer, *, hint="", **_props):
    return Prompt(Inline(Question(message), Field(value, placeholder=hint, pointer=False), gap=1), None, footer)


def required(value):
    return None if len(value) == 4 and value.isdigit() else "Usá cuatro dígitos."


kind = sys.argv[1]
if "--beside" in sys.argv:
    prompts.TextPrompt = beside
with PromptSession("field-demo") as session:
    if kind == "placeholder":
        session.text("Proyecto", placeholder="mi-proyecto", default="demo")
    elif kind == "validation":
        session.text("Código", placeholder="cuatro dígitos", validate=required)
    elif kind == "secret":
        session.secret("Token")
    elif kind == "phrase":
        session.typed_confirmation("Nombre del servicio", "billing")
    else:
        session.select("Etiqueta", [Choice("latest"), Choice("stable")], other=Other(lambda value: None, "por ejemplo, 2.3"))
