"""El mismo menú de acciones que `menu-demo.mjs`, para las pruebas en PTY."""
import json

from cli_prompts import Choice, MenuAction, MenuSection, PromptSession

SECTIONS = [MenuSection("Recursos", [
    MenuAction("crear", "Crear recurso", "Crear", icon="➕"), MenuAction("editar", "Modificar recurso", "Modificar"),
    MenuAction("buscar", "Buscar recursos", "Consultar", searches=[Choice("por-codigo", "Por código"), Choice("por-nombre", "Por nombre")]),
    MenuAction("borrar", "Eliminar recurso", "Eliminar")]),
    MenuSection("Accesos", [
        MenuAction("dar", "Dar acceso a México", "Crear"), MenuAction("quitar", "Quitar acceso", "Eliminar"),
        MenuAction("ver", "Ver documentación del recurso", "Consultar")])]


def next_step(answers):
    if not answers:
        return session.menu("¿Qué querés hacer?", SECTIONS)
    if len(answers) == 1:
        return session.text("Nombre")
    return None


with PromptSession("menu-demo", fixed_header=True) as session:
    result = session.capture(next_step)
print("RESULTADO " + json.dumps(result))
