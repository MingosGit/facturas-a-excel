import json
import sys
from datetime import date
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import generar_datos  # noqa: E402
from facturas import cargar_pedidos, cargar_proveedores, exportar, leer_pdf, validar  # noqa: E402
from facturas.leer import a_numero, buscar_fecha  # noqa: E402


@pytest.fixture(scope="module")
def datos(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("data")
    generar_datos.generar(carpeta)
    proveedores = cargar_proveedores(carpeta / "proveedores.csv")
    pedidos = cargar_pedidos(carpeta / "pedidos.csv")
    verdad = {v["archivo"]: v for v in json.loads((carpeta / "verdad.json").read_text(encoding="utf-8"))}
    leidas = [leer_pdf(p, set(proveedores)) for p in sorted((carpeta / "facturas").glob("*.pdf"))]
    return carpeta, verdad, validar(leidas, proveedores, pedidos)


def test_hay_50_facturas(datos):
    _, verdad, resultados = datos
    assert len(resultados) == len(verdad) == 50


def test_lee_todos_los_campos_bien(datos):
    _, verdad, resultados = datos
    for r in resultados:
        d, v = r.datos, verdad[r.datos.archivo]
        assert d.cif == v["cif"], d.archivo
        assert d.numero == v["numero"], d.archivo
        assert d.fecha == date.fromisoformat(v["fecha"]), d.archivo
        assert d.pedido == v["pedido"], d.archivo
        assert (d.base, d.iva, d.irpf, d.total) == (v["base"], v["iva"], v["irpf"], v["total"]), d.archivo
        assert d.iva_pct == v["iva_pct"], d.archivo


def test_detecta_exactamente_las_incidencias_esperadas(datos):
    _, verdad, resultados = datos
    for r in resultados:
        esperada = verdad[r.datos.archivo]["incidencia_esperada"]
        tipos = [t for t, _ in r.incidencias]
        if esperada == "duplicada":
            # de cada pareja, una es la original (sin incidencia) y otra la duplicada
            assert tipos in ([], ["duplicada"]), r.datos.archivo
        elif esperada:
            assert tipos == [esperada], r.datos.archivo
        else:
            assert tipos == [] or tipos == ["duplicada"], r.datos.archivo
    assert sum(t == "duplicada" for r in resultados for t, _ in r.incidencias) == 3


def test_excel_cuadra(datos, tmp_path):
    from openpyxl import load_workbook
    _, _, resultados = datos
    ruta = exportar(resultados, tmp_path / "c.xlsx", 0.5)
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Resumen", "Facturas", "Asientos", "Incidencias"]
    filas = [r for r in wb["Asientos"].iter_rows(min_row=2, values_only=True) if isinstance(r[0], int)]
    debe = round(sum(f[4] or 0 for f in filas), 2)
    haber = round(sum(f[5] or 0 for f in filas), 2)
    assert debe == haber > 0


@pytest.mark.parametrize("txt,valor", [("1.234,56", 1234.56), ("1,234.56", 1234.56), ("-114,00", -114.0),
                                       ("12,30", 12.3)])
def test_numeros(txt, valor):
    assert a_numero(txt) == valor


@pytest.mark.parametrize("txt,f", [("Fecha: 16/09/2026", date(2026, 9, 16)), ("Date: 2026-10-01", date(2026, 10, 1)),
                                   ("Fecha: 05/11/26", date(2026, 11, 5)), ("3 de octubre de 2026", date(2026, 10, 3)),
                                   ("Fecha 25.10.2026", date(2026, 10, 25))])
def test_fechas(txt, f):
    assert buscar_fecha(txt) == f
