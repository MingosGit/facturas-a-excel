"""Comprobaciones contables de cada factura leída."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .leer import DatosFactura

TOLERANCIA = 0.02          # céntimos de redondeo
TOLERANCIA_PEDIDO = 0.01   # 1 % de diferencia con el pedido


@dataclass
class Resultado:
    datos: DatosFactura
    proveedor: str = ""
    cuenta: str = ""
    incidencias: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.incidencias


def cargar_proveedores(ruta: Path) -> dict[str, dict]:
    with open(ruta, encoding="utf-8") as fh:
        return {r["cif"]: r for r in csv.DictReader(fh)}


def cargar_pedidos(ruta: Path) -> dict[str, dict]:
    with open(ruta, encoding="utf-8") as fh:
        return {r["pedido"]: {**r, "importe_base": float(r["importe_base"])} for r in csv.DictReader(fh)}


def validar(lista: list[DatosFactura], proveedores: dict, pedidos: dict) -> list[Resultado]:
    vistas: dict[tuple[str, str], str] = {}
    resultados = []
    for d in lista:
        r = Resultado(d)
        prov = proveedores.get(d.cif or "")
        r.proveedor = prov["nombre"] if prov else (d.cif or "¿?")
        r.cuenta = prov["cuenta"] if prov else "629 Otros servicios (revisar)"
        inc = r.incidencias

        for aviso in d.avisos:
            inc.append(("aviso_lectura", aviso))
        if not d.completa:
            faltan = [c for c in ("cif", "numero", "fecha", "base", "iva", "total") if getattr(d, c) is None]
            inc.append(("lectura_incompleta", "No se ha encontrado: " + ", ".join(faltan)))
            resultados.append(r)
            continue

        clave = (d.cif, d.numero)
        if clave in vistas:
            inc.append(("duplicada", f"Misma factura que {vistas[clave]}"))
        else:
            vistas[clave] = d.archivo

        esperado = round(d.base + d.iva - d.irpf, 2)
        if abs(esperado - d.total) > TOLERANCIA:
            inc.append(("descuadre_aritmetico",
                        f"Base + IVA - IRPF = {esperado:.2f} pero el total dice {d.total:.2f}"))
        if d.iva_pct is not None and abs(round(d.base * d.iva_pct / 100, 2) - d.iva) > TOLERANCIA:
            inc.append(("iva_incorrecto", f"El {d.iva_pct}% de {d.base:.2f} no es {d.iva:.2f}"))

        if not d.pedido:
            inc.append(("sin_pedido", "La factura no indica pedido de compra"))
        elif d.pedido not in pedidos:
            inc.append(("pedido_inexistente", f"{d.pedido} no existe en el sistema"))
        else:
            p = pedidos[d.pedido]
            if p["cif"] != d.cif:
                inc.append(("pedido_otro_proveedor", f"{d.pedido} es de otro proveedor ({p['cif']})"))
            dif = d.base - p["importe_base"]
            if abs(dif) > TOLERANCIA_PEDIDO * p["importe_base"]:
                inc.append(("importe_distinto_pedido",
                            f"Pedido {p['importe_base']:.2f} € · facturado {d.base:.2f} € ({dif:+.2f} €)"))
        resultados.append(r)
    return resultados
