# SPDX-FileCopyrightText: 2026 irot
# SPDX-License-Identifier: Apache-2.0
"""Piloto en el taller: convierte peticiones reales en borradores y enseña SÓLO cifras.

Uso (en la máquina del taller, nunca en una sesión en la nube):

    .venv/bin/python werkzeug/piloto.py <carpeta_con_pdf_y_stp> <carpeta_de_salida>

* Cada ``nombre.pdf`` (y ``nombre.stp``/``.step`` si existe) → ``<salida>/NN.request.json`` + anexos.
* Por pantalla sólo números: ni nombres de archivo, ni piezas, ni clientes, ni valores leídos.
  Así la salida se puede pegar en el chat sin datos del cliente (memoria: los correos y planos
  reales nunca entran en el contexto).
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from partask import paket
from partask.erzeugen import erzeugen
from partask.pruefen import pruefen

CAMPOS = ("designation", "partNumber", "drawing.number", "drawing.revision", "material", "generalTolerance")


def _campos(dok: dict) -> set[str]:
    teil = dok.get("part", {})
    hay = set()
    if teil.get("source", {}).get("kind") == "drawing":
        hay.add("designation")
    if teil.get("partNumber"):
        hay.add("partNumber")
    for k in ("number", "revision"):
        if teil.get("drawing", {}).get(k):
            hay.add(f"drawing.{k}")
    for k in ("material", "generalTolerance"):
        if dok.get(k):
            hay.add(k)
    return hay


def piloto(entrada: Path, salida: Path) -> dict:
    salida.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(p for p in entrada.iterdir() if p.suffix.lower() == ".pdf")
    campos: Counter[str] = Counter()
    codigos: Counter[str] = Counter()
    merkmale = []
    tiempos = []
    sin_texto = con_step = validos = 0
    for n, pdf in enumerate(pdfs, start=1):
        step = next((pdf.with_suffix(s) for s in (".stp", ".step", ".STP", ".STEP") if pdf.with_suffix(s).exists()),
                    None)
        con_step += step is not None
        inicio = time.perf_counter()
        entwurf = erzeugen(zeichnung=pdf, step=step)
        tiempos.append(time.perf_counter() - inicio)
        carpeta = salida / f"{n:02d}"
        carpeta.mkdir(exist_ok=True)
        (carpeta / "request.json").write_text(json.dumps(entwurf.dokument, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8")
        for ruta, datos in entwurf.anhaenge.items():
            (carpeta / ruta).write_bytes(datos)
        resultado = pruefen(paket.laden(carpeta / "request.json"))
        validos += resultado.gueltig
        codigos.update(resultado.codes())
        campos.update(_campos(entwurf.dokument))
        merkmale.append(len(entwurf.dokument.get("features", [])))
        sin_texto += any("ohne Textebene" in h for h in entwurf.hinweise)
    total = len(pdfs)
    return {
        "planos": total,
        "con_step": con_step,
        "sin_capa_de_texto": sin_texto,
        "borradores_validos": validos,
        "cajetin_leido": {c: f"{campos[c]}/{total}" for c in CAMPOS},
        "caracteristicas_por_plano": {"min": min(merkmale, default=0), "max": max(merkmale, default=0),
                                      "total": sum(merkmale)},
        "segundos_por_plano": round(sum(tiempos) / total, 2) if total else 0,
        "avisos": dict(sorted(codigos.items())),
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    destino = Path(sys.argv[2])
    if destino.exists() and any(destino.iterdir()):
        print(f"{destino} no está vacía; elige otra carpeta", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(piloto(Path(sys.argv[1]), destino), ensure_ascii=False, indent=2))
