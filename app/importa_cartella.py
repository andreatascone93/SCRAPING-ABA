"""Uso: uv run python app/importa_cartella.py "<cartella con i PDF>" """
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import importa  # noqa: E402

cartella = Path(sys.argv[1]).expanduser()
esiti = importa.importa_cartella(cartella, avanzamento=lambda i, n, f: print(f"[{i}/{n}] {f}", flush=True))
for e in esiti:
    print(f"{e.stato.upper():14} {e.file}\n               -> {e.dettaglio} | {e.cartella}")
print("\nRIEPILOGO:", dict(Counter(e.stato for e in esiti)))
