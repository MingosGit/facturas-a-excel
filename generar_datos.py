"""Genera 50 facturas PDF inventadas, con formatos distintos por proveedor.

Todos los datos (empresas, CIF, importes) son ficticios.
También crea:
  data/pedidos.csv      -> pedidos de compra con los que cruzar las facturas
  data/proveedores.csv  -> maestro de proveedores (CIF, nombre, cuenta contable)
  data/verdad.json      -> lo que debería salir de cada factura (para los tests)

Uso:  python generar_datos.py [carpeta_salida]
"""
from __future__ import annotations

import csv
import json
import random
import sys
from dataclasses import dataclass, asdict, field
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

SEMILLA = 2026
W, H = A4

PROVEEDORES = [
    # cif, nombre, cuenta, plantilla, iva, irpf, color
    ("B08451327", "Papelería Montseny S.L.", "629 Otros servicios", "clasica", 21, 0, "#1f4e79"),
    ("A43918265", "Logística Delta Ebro S.A.", "624 Transportes", "moderna", 21, 0, "#c0392b"),
    ("B65027719", "Tecnosuministros Garraf S.L.", "628 Suministros", "inglesa", 21, 0, "#16a085"),
    ("B17730486", "Embalajes del Vallès S.L.", "600 Compras de mercaderías", "caja", 21, 0, "#8e44ad"),
    ("B25664091", "Cafés y Catering Penedès S.L.", "629 Otros servicios", "ticket", 10, 0, "#a0522d"),
    ("47829163K", "Marta Soler Consultoría", "623 Servicios profesionales", "autonomo", 21, 15, "#2c3e50"),
]

CONCEPTOS = {
    "clasica": [("Paquete folios A4 80 g (500 h)", 3.95), ("Archivador palanca lomo ancho", 2.40),
                ("Bolígrafos azules (caja 50)", 11.90), ("Tóner impresora láser", 64.50),
                ("Post-it 76x76 (pack 12)", 8.75)],
    "moderna": [("Transporte paletizado Barcelona-Zaragoza", 185.00), ("Recargo combustible", 22.40),
                ("Grupaje nacional (por palé)", 96.00), ("Entrega urgente 24 h", 48.50)],
    "inglesa": [("Monitor 27\" IPS", 219.00), ("Teclado inalámbrico", 34.90), ("Docking station USB-C", 129.00),
                ("Cable HDMI 2 m", 7.80), ("Ratón ergonómico", 42.00)],
    "caja": [("Caja cartón doble canal 60x40x40", 1.38), ("Film estirable 23 my (bobina)", 14.20),
             ("Cantoneras cartón 1 m", 0.42), ("Palé europeo EPAL", 11.50), ("Cinta adhesiva 75 mm", 2.10)],
    "ticket": [("Servicio de café reunión (10 pax)", 38.00), ("Bandeja de bocadillos", 29.50),
               ("Agua mineral 50 cl (caja 24)", 9.60), ("Catering comida equipo", 145.00)],
    "autonomo": [("Consultoría mejora de procesos (horas)", 55.00), ("Taller de formación interna", 420.00),
                 ("Informe de diagnóstico", 650.00)],
}


@dataclass
class Factura:
    archivo: str
    cif: str
    proveedor: str
    numero: str
    fecha: str  # ISO
    pedido: str | None
    base: float
    iva_pct: int
    iva: float
    irpf_pct: int
    irpf: float
    total: float
    lineas: list = field(default_factory=list)
    plantilla: str = ""
    incidencia_esperada: str | None = None


def r2(x: float) -> float:
    return round(x + 1e-9, 2)


# ---------- formatos de número y fecha de cada proveedor ----------
def eur(x: float) -> str:  # 1.234,56
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def usd(x: float) -> str:  # 1,234.56
    return f"{x:,.2f}"


def fecha_txt(d: date, plantilla: str) -> str:
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    return {
        "clasica": d.strftime("%d/%m/%Y"),
        "moderna": d.strftime("%d-%m-%Y"),
        "inglesa": d.strftime("%Y-%m-%d"),
        "caja": d.strftime("%d/%m/%y"),
        "ticket": f"{d.day} de {meses[d.month - 1]} de {d.year}",
        "autonomo": d.strftime("%d.%m.%Y"),
    }[plantilla]


# ---------- dibujo de cada plantilla ----------
def cabecera_empresa(c: Canvas, f: Factura, x: float, y: float, color: str, align="left"):
    c.setFillColor(colors.HexColor(color))
    c.setFont("Helvetica-Bold", 15)
    draw = c.drawString if align == "left" else c.drawRightString
    draw(x, y, f.proveedor)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 8.5)
    draw(x, y - 13, f"CIF/NIF: {f.cif}")
    draw(x, y - 24, "C/ Inventada, 12 · 08000 Barcelona")


def cliente(c: Canvas, x: float, y: float, titulo="Facturar a"):
    c.setFont("Helvetica-Bold", 9)
    c.drawString(x, y, titulo)
    c.setFont("Helvetica", 9)
    c.drawString(x, y - 12, "Demo Planificación S.L. (empresa ficticia)")
    c.drawString(x, y - 23, "CIF: B00000000")


def tabla(c: Canvas, f: Factura, y: float, fmt, cols=("Concepto", "Cant.", "Precio", "Importe"), color="#333333"):
    xs = [20 * mm, 120 * mm, 150 * mm, 190 * mm]
    c.setFillColor(colors.HexColor(color))
    c.rect(18 * mm, y - 3, 174 * mm, 14, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(xs[0], y + 1, cols[0])
    for i in (1, 2, 3):
        c.drawRightString(xs[i], y + 1, cols[i])
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    y -= 16
    for concepto, cant, precio in f.lineas:
        c.drawString(xs[0], y, concepto)
        c.drawRightString(xs[1], y, f"{cant:g}")
        c.drawRightString(xs[2], y, fmt(precio))
        c.drawRightString(xs[3], y, fmt(r2(cant * precio)))
        y -= 13
    c.setStrokeColor(colors.HexColor("#999999"))
    c.line(18 * mm, y + 6, 192 * mm, y + 6)
    return y - 10


def totales(c: Canvas, filas, y: float, x_label=135 * mm, x_val=190 * mm, bold_last=True):
    for i, (label, val) in enumerate(filas):
        last = i == len(filas) - 1
        c.setFont("Helvetica-Bold" if (last and bold_last) else "Helvetica", 10 if last else 9)
        c.drawString(x_label, y, label)
        c.drawRightString(x_val, y, val)
        y -= 14
    return y


def pie(c: Canvas, texto: str):
    c.setFont("Helvetica-Oblique", 7)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawCentredString(W / 2, 12 * mm, texto)
    c.setFillColor(colors.black)


def plantilla_clasica(c, f, color):
    cabecera_empresa(c, f, 20 * mm, H - 25 * mm, color)
    c.setFont("Helvetica-Bold", 20)
    c.drawRightString(190 * mm, H - 25 * mm, "FACTURA")
    c.setFont("Helvetica", 9.5)
    c.drawRightString(190 * mm, H - 33 * mm, f"FACTURA Nº {f.numero}")
    c.drawRightString(190 * mm, H - 39 * mm, f"Fecha: {fecha_txt(date.fromisoformat(f.fecha), 'clasica')}")
    if f.pedido:
        c.drawRightString(190 * mm, H - 45 * mm, f"Pedido: {f.pedido}")
    cliente(c, 20 * mm, H - 55 * mm)
    y = tabla(c, f, H - 80 * mm, eur, color=color)
    totales(c, [("Base imponible", eur(f.base) + " €"), (f"IVA {f.iva_pct}%", eur(f.iva) + " €"),
                ("TOTAL", eur(f.total) + " €")], y)
    pie(c, "Forma de pago: transferencia a 30 días · Documento de demostración con datos inventados")


def plantilla_moderna(c, f, color):
    c.setFillColor(colors.HexColor(color))
    c.rect(0, H - 38 * mm, W, 38 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 17)
    c.drawString(20 * mm, H - 18 * mm, f.proveedor)
    c.setFont("Helvetica", 8.5)
    c.drawString(20 * mm, H - 25 * mm, f"CIF {f.cif} · Polígono Ficticio, nave 3 · Tortosa")
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(190 * mm, H - 18 * mm, f"Factura: {f.numero}")
    c.setFont("Helvetica", 9)
    c.drawRightString(190 * mm, H - 25 * mm, f"Fecha de emisión: {fecha_txt(date.fromisoformat(f.fecha), 'moderna')}")
    c.setFillColor(colors.black)
    cliente(c, 20 * mm, H - 50 * mm, "Cliente")
    if f.pedido:
        c.setFont("Helvetica", 9)
        c.drawString(110 * mm, H - 50 * mm, f"Su referencia (pedido): {f.pedido}")
    y = tabla(c, f, H - 75 * mm, eur, cols=("Servicio", "Uds.", "Tarifa", "Total"), color=color)
    totales(c, [("Subtotal", eur(f.base)), ("Cuota IVA (21%)", eur(f.iva)), ("Total factura (EUR)", eur(f.total))], y)
    pie(c, "Logística Delta Ebro · datos inventados para una demo")


def plantilla_inglesa(c, f, color):
    cabecera_empresa(c, f, 190 * mm, H - 22 * mm, color, align="right")
    c.setFont("Helvetica-Bold", 22)
    c.setFillColor(colors.HexColor(color))
    c.drawString(20 * mm, H - 24 * mm, "INVOICE")
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 32 * mm, f"Invoice No. {f.numero}")
    c.drawString(20 * mm, H - 38 * mm, f"Date: {fecha_txt(date.fromisoformat(f.fecha), 'inglesa')}")
    if f.pedido:
        c.drawString(20 * mm, H - 44 * mm, f"PO: {f.pedido}")
    cliente(c, 20 * mm, H - 56 * mm, "Bill to")
    y = tabla(c, f, H - 80 * mm, usd, cols=("Item", "Qty", "Unit price", "Amount"), color=color)
    totales(c, [("Net amount", usd(f.base) + " EUR"), ("VAT 21%", usd(f.iva) + " EUR"),
                ("Total due", usd(f.total) + " EUR")], y)
    pie(c, "Payment terms: 60 days · Demo document, fictitious data")


def plantilla_caja(c, f, color):
    cabecera_empresa(c, f, 20 * mm, H - 22 * mm, color)
    c.setStrokeColor(colors.HexColor(color))
    c.setLineWidth(1.2)
    c.rect(120 * mm, H - 50 * mm, 72 * mm, 30 * mm)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(123 * mm, H - 26 * mm, "FACTURA")
    c.setFont("Helvetica", 9)
    c.drawString(123 * mm, H - 33 * mm, f"Núm. factura: {f.numero}")
    c.drawString(123 * mm, H - 39 * mm, f"Fecha: {fecha_txt(date.fromisoformat(f.fecha), 'caja')}")
    c.drawString(123 * mm, H - 45 * mm, f"Nº pedido: {f.pedido or '—'}")
    cliente(c, 20 * mm, H - 50 * mm)
    y = tabla(c, f, H - 72 * mm, eur, cols=("Artículo", "Cantidad", "Precio ud.", "Importe"), color=color)
    totales(c, [("Base", eur(f.base)), ("IVA (21%)", eur(f.iva)), ("Importe total", eur(f.total) + " EUR")], y)
    pie(c, "Embalajes del Vallès · documento ficticio")


def plantilla_ticket(c, f, color):
    c.setFont("Helvetica-Bold", 16)
    c.setFillColor(colors.HexColor(color))
    c.drawCentredString(W / 2, H - 22 * mm, f.proveedor.upper())
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(W / 2, H - 28 * mm, f"NIF {f.cif} · Vilafranca del Penedès (dirección ficticia)")
    c.setFont("Helvetica", 9.5)
    c.drawCentredString(W / 2, H - 38 * mm, f"Factura {f.numero} · {fecha_txt(date.fromisoformat(f.fecha), 'ticket')}")
    if f.pedido:
        c.drawCentredString(W / 2, H - 44 * mm, f"Ref. pedido cliente {f.pedido}")
    cliente(c, 20 * mm, H - 56 * mm, "Cliente")
    y = tabla(c, f, H - 78 * mm, eur, cols=("Descripción", "Cant", "PVP", "Importe"), color=color)
    totales(c, [("Base imponible", eur(f.base) + " €"), ("IVA reducido 10%", eur(f.iva) + " €"),
                ("TOTAL A PAGAR", eur(f.total) + " €")], y)
    pie(c, "Gracias por su confianza · datos inventados")


def plantilla_autonomo(c, f, color):
    c.setFont("Helvetica-Bold", 14)
    c.drawString(20 * mm, H - 22 * mm, f.proveedor)
    c.setFont("Helvetica", 8.5)
    c.drawString(20 * mm, H - 28 * mm, f"NIF: {f.cif} · Profesional autónoma (persona ficticia)")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, H - 40 * mm, f"Factura n.º {f.numero}")
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, H - 46 * mm, f"Fecha {fecha_txt(date.fromisoformat(f.fecha), 'autonomo')}")
    if f.pedido:
        c.drawString(20 * mm, H - 52 * mm, f"Pedido de compra: {f.pedido}")
    cliente(c, 120 * mm, H - 40 * mm, "Cliente")
    y = tabla(c, f, H - 72 * mm, eur, cols=("Concepto", "Uds", "Precio", "Importe"), color=color)
    totales(c, [("Base imponible", eur(f.base)), (f"IVA {f.iva_pct} %", eur(f.iva)),
                (f"Retención IRPF ({f.irpf_pct} %)", "-" + eur(f.irpf)), ("Total a percibir", eur(f.total))], y)
    pie(c, "Operación sujeta a retención · datos inventados")


PLANTILLAS = {
    "clasica": plantilla_clasica, "moderna": plantilla_moderna, "inglesa": plantilla_inglesa,
    "caja": plantilla_caja, "ticket": plantilla_ticket, "autonomo": plantilla_autonomo,
}


def generar(salida: Path) -> None:
    rnd = random.Random(SEMILLA)
    carpeta = salida / "facturas"
    carpeta.mkdir(parents=True, exist_ok=True)
    for old in carpeta.glob("*.pdf"):
        old.unlink()

    facturas: list[Factura] = []
    pedidos = []
    contador = {p[0]: rnd.randint(100, 900) for p in PROVEEDORES}
    inicio = date(2026, 9, 1)

    for i in range(47):  # 47 facturas "normales"; luego se añaden 3 duplicadas = 50 PDF
        cif, nombre, _cuenta, plant, iva_pct, irpf_pct, _color = PROVEEDORES[i % len(PROVEEDORES)]
        contador[cif] += rnd.randint(1, 9)
        prefijo = {"clasica": "PM-2026-", "moderna": "LDE/26/", "inglesa": "TG", "caja": "EV",
                   "ticket": "CP-", "autonomo": "2026-"}[plant]
        numero = f"{prefijo}{contador[cif]:04d}"
        fecha = inicio + timedelta(days=rnd.randint(0, 85))
        cantidades = {"caja": [50, 100, 200, 400, 800], "clasica": [2, 5, 10, 20, 40],
                      "inglesa": [1, 2, 3, 5, 10]}.get(plant, [1, 1, 2, 3, 6])
        lineas = [(c, rnd.choice(cantidades), p)
                  for c, p in rnd.sample(CONCEPTOS[plant], k=rnd.randint(1, min(4, len(CONCEPTOS[plant]))))]
        base = r2(sum(r2(q * p) for _, q, p in lineas))
        iva = r2(base * iva_pct / 100)
        irpf = r2(base * irpf_pct / 100)
        total = r2(base + iva - irpf)
        pedido = f"PO-{4500100 + i:07d}"
        incid = None

        pedido_base = base
        if i in (6, 19, 33):           # el proveedor factura más de lo pedido
            pedido_base = r2(base * 0.9)
            incid = "importe_distinto_pedido"
        elif i == 11:                  # factura sin referencia de pedido
            pedido = None
            incid = "sin_pedido"
        elif i == 26:                  # pedido que no existe en el sistema
            incid = "pedido_inexistente"
        elif i == 40:                  # error aritmético en la propia factura
            total = r2(total + 10)
            incid = "descuadre_aritmetico"

        if pedido and i != 26:
            pedidos.append({"pedido": pedido, "cif": cif, "importe_base": f"{pedido_base:.2f}",
                            "fecha": (fecha - timedelta(days=rnd.randint(3, 20))).isoformat()})

        f = Factura(archivo="", cif=cif, proveedor=nombre, numero=numero, fecha=fecha.isoformat(),
                    pedido=pedido, base=base, iva_pct=iva_pct, iva=iva, irpf_pct=irpf_pct, irpf=irpf,
                    total=total, lineas=lineas, plantilla=plant, incidencia_esperada=incid)
        facturas.append(f)

    # 3 duplicadas: el mismo documento llega dos veces (por email y escaneado, típico)
    for idx in (3, 15, 29):
        orig = facturas[idx]
        dup = Factura(**{**asdict(orig), "incidencia_esperada": "duplicada"})
        dup.lineas = orig.lineas
        facturas.append(dup)

    rnd.shuffle(facturas)
    nombres_raros = ["scan_{:03d}.pdf", "Factura_{:03d}.pdf", "doc{:03d}.pdf", "FW_factura_{:03d}.pdf", "img_{:03d}.pdf"]
    for n, f in enumerate(facturas, 1):
        f.archivo = rnd.choice(nombres_raros).format(n)
        color = next(p[6] for p in PROVEEDORES if p[0] == f.cif)
        c = Canvas(str(carpeta / f.archivo), pagesize=A4)
        c.setTitle(f"Factura {f.numero}")
        PLANTILLAS[f.plantilla](c, f, color)
        c.showPage()
        c.save()

    with open(salida / "pedidos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["pedido", "cif", "importe_base", "fecha"])
        w.writeheader()
        w.writerows(sorted(pedidos, key=lambda p: p["pedido"]))

    with open(salida / "proveedores.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cif", "nombre", "cuenta"])
        for cif, nombre, cuenta, *_ in PROVEEDORES:
            w.writerow([cif, nombre, cuenta])

    verdad = [{k: v for k, v in asdict(f).items() if k not in ("lineas",)} for f in facturas]
    (salida / "verdad.json").write_text(json.dumps(verdad, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(facturas)} facturas PDF en {carpeta}")


if __name__ == "__main__":
    generar(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
