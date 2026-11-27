"""Lectura de una factura PDF y extracción de sus campos.

No depende de la plantilla de cada proveedor: busca etiquetas habituales
("Base imponible", "Subtotal", "Net amount"...) y formatos de número y fecha
de España e internacionales.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pdfplumber

IMPORTE = r"-?\d{1,3}(?:[.,]\d{3})*[.,]\d{2}"
CIF_NIF = r"\b(?:[A-HJNP-SUVW]\d{8}|\d{8}[A-Z])\b"
PEDIDO = r"\bPO-\d{7}\b"

MESES = {m: i for i, m in enumerate(
    ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
     "septiembre", "octubre", "noviembre", "diciembre"], 1)}

ETIQUETAS_NUMERO = [
    r"FACTURA\s+N[ºo°]\s*",
    r"Factura\s+n\.?\s*º\s*",
    r"Núm\.?\s*factura:?\s*",
    r"Invoice\s+No\.?\s*",
    r"Factura:\s*",
    r"Factura\s+(?=[A-Z]{1,4}-?\d)",
]
NUMERO = r"([A-Z]{0,4}[-/]?\d[\w/\-]*)"

# (campo, regex de la etiqueta al principio de la línea)
ETIQUETAS_IMPORTE = [
    ("irpf", r"Retenci[oó]n\s+IRPF"),
    ("iva", r"(?:Cuota\s+)?IVA\b|VAT\b"),
    ("base", r"Base(?:\s+imponible)?\b|Subtotal\b|Net\s+amount\b"),
    ("total", r"TOTAL\b|Total\s+(?:factura|due|a\s+percibir|a\s+pagar)\b|Importe\s+total\b"),
]


@dataclass
class DatosFactura:
    archivo: str
    texto: str = ""
    cif: str | None = None
    numero: str | None = None
    fecha: date | None = None
    pedido: str | None = None
    base: float | None = None
    iva_pct: int | None = None
    iva: float | None = None
    irpf_pct: int = 0
    irpf: float = 0.0
    total: float | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def completa(self) -> bool:
        return None not in (self.cif, self.numero, self.fecha, self.base, self.iva, self.total)


def a_numero(txt: str) -> float:
    """'1.234,56' -> 1234.56 ; '1,234.56' -> 1234.56 ; '-114,00' -> -114.0"""
    txt = txt.strip()
    decimal = txt[-3]
    miles = "." if decimal == "," else ","
    return float(txt.replace(miles, "").replace(decimal, "."))


def buscar_fecha(texto: str) -> date | None:
    patrones = [
        (r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: date(int(m[1]), int(m[2]), int(m[3]))),
        (r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", lambda m: date(int(m[3]), int(m[2]), int(m[1]))),
        (r"\b(\d{1,2})/(\d{1,2})/(\d{2})\b", lambda m: date(2000 + int(m[3]), int(m[2]), int(m[1]))),
        (r"\b(\d{1,2}) de (\w+) de (\d{4})\b",
         lambda m: date(int(m[3]), MESES[m[2].lower()], int(m[1])) if m[2].lower() in MESES else None),
    ]
    candidatos = []
    for patron, conv in patrones:
        for m in re.finditer(patron, texto):
            try:
                d = conv(m)
            except ValueError:
                continue
            if d:
                candidatos.append((m.start(), d))
    return min(candidatos)[1] if candidatos else None


def extraer_campos(texto: str, archivo: str, cifs_conocidos: set[str], cif_propio: str) -> DatosFactura:
    d = DatosFactura(archivo=archivo, texto=texto)

    cifs = [c for c in re.findall(CIF_NIF, texto) if c != cif_propio]
    conocidos = [c for c in cifs if c in cifs_conocidos]
    d.cif = conocidos[0] if conocidos else (cifs[0] if cifs else None)
    if d.cif and d.cif not in cifs_conocidos:
        d.avisos.append(f"Proveedor {d.cif} no está en el maestro")

    for etiqueta in ETIQUETAS_NUMERO:
        m = re.search(etiqueta + NUMERO, texto, flags=re.IGNORECASE if "Factura:" not in etiqueta else 0)
        if m:
            d.numero = m.group(1)
            break

    d.fecha = buscar_fecha(texto)
    m = re.search(PEDIDO, texto)
    d.pedido = m.group(0) if m else None

    for linea in texto.splitlines():
        linea = linea.strip()
        for campo, etiqueta in ETIQUETAS_IMPORTE:
            if re.match(etiqueta, linea, flags=re.IGNORECASE if campo != "total" else 0):
                importes = re.findall(IMPORTE, linea)
                if not importes:
                    continue
                valor = abs(a_numero(importes[-1]))
                pct = re.search(r"(\d{1,2})\s*%", linea)
                if campo == "iva":
                    d.iva, d.iva_pct = valor, int(pct.group(1)) if pct else None
                elif campo == "irpf":
                    d.irpf, d.irpf_pct = valor, int(pct.group(1)) if pct else 0
                elif getattr(d, campo) is None:
                    setattr(d, campo, valor)
                break
    return d


def leer_pdf(ruta: Path, cifs_conocidos: set[str], cif_propio: str = "B00000000") -> DatosFactura:
    with pdfplumber.open(ruta) as pdf:
        texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
    datos = extraer_campos(texto, ruta.name, cifs_conocidos, cif_propio)
    if not texto.strip():
        datos.avisos.append("PDF sin texto (¿escaneado?)")
    return datos
