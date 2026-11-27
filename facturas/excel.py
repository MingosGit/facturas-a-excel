"""Exporta el resultado a un Excel listo para contabilizar."""
from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .validar import Resultado

AZUL = "1F4E79"
CABECERA = PatternFill("solid", fgColor=AZUL)
FUENTE_CAB = Font(bold=True, color="FFFFFF")
ROJO_SUAVE = PatternFill("solid", fgColor="FDE2E1")
VERDE_SUAVE = PatternFill("solid", fgColor="E3F4E8")
EUROS = '#,##0.00 "€";-#,##0.00 "€"'
FINO = Side(style="thin", color="D0D7DE")

NOMBRES = {
    "duplicada": "Factura duplicada",
    "importe_distinto_pedido": "Importe distinto al pedido",
    "sin_pedido": "Sin pedido de compra",
    "pedido_inexistente": "Pedido inexistente",
    "pedido_otro_proveedor": "Pedido de otro proveedor",
    "descuadre_aritmetico": "Descuadre en la factura",
    "iva_incorrecto": "IVA mal calculado",
    "lectura_incompleta": "No se ha podido leer entera",
    "aviso_lectura": "Aviso de lectura",
}


def _cabecera(ws, columnas, anchos):
    ws.append(columnas)
    for i, ancho in enumerate(anchos, 1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font = CABECERA, FUENTE_CAB
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"


def _bordes(ws):
    for fila in ws.iter_rows(min_row=2):
        for c in fila:
            c.border = Border(bottom=FINO)


def exportar(resultados: list[Resultado], salida: Path, segundos: float) -> Path:
    wb = Workbook()

    # 1. Registro de facturas
    ws = wb.active
    ws.title = "Facturas"
    cols = ["Estado", "Fecha", "Proveedor", "CIF", "Nº factura", "Pedido", "Cuenta de gasto",
            "Base", "% IVA", "Cuota IVA", "% IRPF", "Retención IRPF", "Total", "Archivo", "Incidencias"]
    _cabecera(ws, cols, [11, 11, 30, 12, 15, 13, 27, 12, 7, 12, 7, 13, 13, 20, 55])
    for r in sorted(resultados, key=lambda x: (x.datos.fecha is None, x.datos.fecha or date.min, x.datos.archivo)):
        d = r.datos
        ws.append(["OK" if r.ok else "REVISAR", d.fecha, r.proveedor, d.cif, d.numero, d.pedido, r.cuenta,
                   d.base, (d.iva_pct or 0) / 100, d.iva, d.irpf_pct / 100, d.irpf, d.total, d.archivo,
                   " · ".join(det for _, det in r.incidencias)])
    n = ws.max_row
    for fila in ws.iter_rows(min_row=2, max_row=n):
        fila[1].number_format = "dd/mm/yyyy"
        for i in (7, 9, 11, 12):
            fila[i].number_format = EUROS
        for i in (8, 10):
            fila[i].number_format = "0%"
        fila[0].font = Font(bold=True, color="1E7E34" if fila[0].value == "OK" else "C0392B")
    ws.conditional_formatting.add(f"A2:O{n}", FormulaRule(formula=['$A2="REVISAR"'], fill=ROJO_SUAVE))
    ws.auto_filter.ref = f"A1:O{n}"
    ws.append([])
    ws.append(["", "", "TOTALES", "", "", "", "", f"=SUM(H2:H{n})", "", f"=SUM(J2:J{n})", "",
               f"=SUM(L2:L{n})", f"=SUM(M2:M{n})"])
    for i in (8, 10, 12, 13):
        c = ws.cell(row=ws.max_row, column=i)
        c.number_format, c.font = EUROS, Font(bold=True)
    ws.cell(row=ws.max_row, column=3).font = Font(bold=True)
    _bordes(ws)

    # 2. Asientos contables (solo facturas OK)
    wa = wb.create_sheet("Asientos")
    _cabecera(wa, ["Asiento", "Fecha", "Cuenta", "Concepto", "Debe", "Haber"], [9, 11, 34, 42, 13, 13])
    num = 0
    for r in resultados:
        if not r.ok:
            continue
        d = r.datos
        num += 1
        concepto = f"Fra. {d.numero} {r.proveedor}"
        lineas = [(r.cuenta, d.base, None), ("472 H.P. IVA soportado", d.iva, None)]
        if d.irpf:
            lineas.append(("4751 H.P. acreedora por retenciones", None, d.irpf))
        lineas.append((f"400 Proveedores · {r.proveedor}", None, d.total))
        for cuenta, debe, haber in lineas:
            wa.append([num, d.fecha, cuenta, concepto, debe, haber])
    for fila in wa.iter_rows(min_row=2):
        fila[1].number_format = "dd/mm/yyyy"
        fila[4].number_format = fila[5].number_format = EUROS
        if fila[0].value % 2 == 0:
            for c in fila:
                c.fill = PatternFill("solid", fgColor="F3F6F9")
    m = wa.max_row
    wa.append(["", "", "", "Sumas (deben cuadrar)", f"=SUM(E2:E{m})", f"=SUM(F2:F{m})"])
    for i in (4, 5, 6):
        wa.cell(row=wa.max_row, column=i).font = Font(bold=True)
    wa.cell(row=wa.max_row, column=5).number_format = wa.cell(row=wa.max_row, column=6).number_format = EUROS

    # 3. Incidencias
    wi = wb.create_sheet("Incidencias")
    _cabecera(wi, ["Archivo", "Proveedor", "Nº factura", "Tipo", "Detalle"], [20, 30, 15, 28, 70])
    for r in resultados:
        for tipo, det in r.incidencias:
            wi.append([r.datos.archivo, r.proveedor, r.datos.numero, NOMBRES.get(tipo, tipo), det])
    _bordes(wi)

    # 4. Resumen
    wr = wb.create_sheet("Resumen", 0)
    wr.column_dimensions["A"].width = 38
    wr.column_dimensions["B"].width = 18
    ok = [r for r in resultados if r.ok]
    tipos = Counter(t for r in resultados for t, _ in r.incidencias)
    filas = [
        ("Facturas procesadas", len(resultados)),
        ("Listas para contabilizar", len(ok)),
        ("Para revisar", len(resultados) - len(ok)),
        ("Base imponible contabilizable", sum(r.datos.base for r in ok)),
        ("IVA soportado contabilizable", sum(r.datos.iva for r in ok)),
        ("Tiempo de proceso (segundos)", round(segundos, 1)),
        ("", ""),
        ("Incidencias por tipo", ""),
    ] + [(NOMBRES.get(t, t), c) for t, c in tipos.most_common()]
    wr["A1"] = "Facturas PDF → tabla contable"
    wr["A1"].font = Font(bold=True, size=16, color=AZUL)
    wr["A2"] = "Demo con datos inventados · github.com/MingosGit"
    wr["A2"].font = Font(italic=True, color="777777")
    for i, (k, v) in enumerate(filas, start=4):
        wr.cell(row=i, column=1, value=k)
        c = wr.cell(row=i, column=2, value=v)
        if isinstance(v, float) and "Tiempo" not in k:
            c.number_format = EUROS
        if k == "Incidencias por tipo":
            wr.cell(row=i, column=1).font = Font(bold=True)
    wr["B5"].fill, wr["B6"].fill = VERDE_SUAVE, ROJO_SUAVE

    salida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(salida)
    return salida
