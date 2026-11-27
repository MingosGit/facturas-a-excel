"""Procesa una carpeta de facturas PDF y genera el Excel contable.

Uso:
    python procesar.py                       # usa data/ de ejemplo
    python procesar.py carpeta_pdfs --pedidos pedidos.csv --proveedores proveedores.csv -o salida.xlsx
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from facturas import cargar_pedidos, cargar_proveedores, exportar, leer_pdf, validar


def main() -> None:
    ap = argparse.ArgumentParser(description="Facturas PDF → tabla contable")
    ap.add_argument("carpeta", nargs="?", default="data/facturas", type=Path)
    ap.add_argument("--pedidos", default="data/pedidos.csv", type=Path)
    ap.add_argument("--proveedores", default="data/proveedores.csv", type=Path)
    ap.add_argument("-o", "--salida", default="salida/contabilidad.xlsx", type=Path)
    args = ap.parse_args()

    inicio = time.perf_counter()
    proveedores = cargar_proveedores(args.proveedores)
    pedidos = cargar_pedidos(args.pedidos)
    pdfs = sorted(args.carpeta.glob("*.pdf"))
    leidas = [leer_pdf(p, set(proveedores)) for p in pdfs]
    resultados = validar(leidas, proveedores, pedidos)
    segundos = time.perf_counter() - inicio
    ruta = exportar(resultados, args.salida, segundos)

    ok = sum(r.ok for r in resultados)
    print(f"{len(pdfs)} facturas leídas en {segundos:.1f} s")
    print(f"  ✔ {ok} listas para contabilizar")
    print(f"  ✖ {len(resultados) - ok} para revisar:")
    for r in resultados:
        for _, det in r.incidencias:
            print(f"      {r.datos.archivo:<22} {det}")
    print(f"Excel: {ruta}")


if __name__ == "__main__":
    main()
