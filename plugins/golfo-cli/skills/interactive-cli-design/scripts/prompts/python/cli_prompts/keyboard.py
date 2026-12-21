"""Teclado de las preguntas: cada secuencia del lector compartido llega con su nombre, igual que `keyboard.mjs`."""

from .keys import describe_key
from .terminal_keyboard import SequenceReader


class Keyboard(SequenceReader):
    """`start()` toma el teclado y cada tecla llega a `on_key` desde el hilo lector. Ctrl+C sigue siendo una señal, para
    cortar también un subproceso o una espera del hilo principal."""

    def __init__(self, on_key, on_end=lambda: None, input_stream=None):
        super().__init__(lambda sequence: on_key(describe_key(sequence)), on_end, input_stream, keep_signals=True)
