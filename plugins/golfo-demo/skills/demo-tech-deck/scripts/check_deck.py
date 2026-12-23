"""Verifica un deck técnico: `python3 -B -I scripts/check_deck.py <carpeta-del-deck>`.

Las reglas son las mismas para todas las presentaciones del plugin y viven en `tools/check_presentation.py`.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from check_presentation import check_deck, main, secret_problems, srcset_urls  # noqa: E402,F401

if __name__ == "__main__":
    sys.exit(main())
