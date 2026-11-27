# Facturas PDF → tabla contable

![Demo](demo/demo.gif)

Le das una carpeta de facturas PDF de proveedores distintos y te devuelve un Excel listo para contabilizar, con las facturas problemáticas ya marcadas.

```
$ python procesar.py
50 facturas leídas en 0.6 s
  ✔ 41 listas para contabilizar
  ✖ 9 para revisar:
      Factura_012.pdf        Misma factura que FW_factura_043.pdf
      img_034.pdf            Pedido 639.00 € · facturado 710.00 € (+71.00 €)
      FW_factura_031.pdf     Base + IVA - IRPF = 236.50 pero el total dice 246.50
      ...
Excel: salida/contabilidad.xlsx
```

## Qué hace

1. **Lee cada PDF** sin plantillas por proveedor: busca las etiquetas habituales (*Base imponible*, *Subtotal*, *Net amount*, *Cuota IVA*, *Retención IRPF*…) y entiende números y fechas en formato español e internacional (`1.234,56` / `1,234.56`, `16/09/2026`, `2026-09-16`, `30 de octubre de 2026`…).
2. **Identifica al proveedor** por su CIF/NIF contra el maestro de proveedores y le asigna su cuenta de gasto.
3. **Valida cada factura**:
   - facturas **duplicadas** (la misma factura llega dos veces, por email y escaneada);
   - **descuadres**: base + IVA − IRPF ≠ total, o IVA mal calculado;
   - cruce con **pedidos de compra**: sin pedido, pedido que no existe, pedido de otro proveedor o importe distinto al pedido (más de un 1 %).
4. **Genera el Excel** con cuatro hojas:
   - **Resumen**: cuántas están listas, cuántas hay que revisar y por qué;
   - **Facturas**: registro completo, con las que hay que revisar en rojo;
   - **Asientos**: los asientos contables de las facturas correctas (gasto, IVA soportado, retenciones y proveedor), con el debe y el haber cuadrados;
   - **Incidencias**: qué falla en cada factura, en lenguaje claro.

## Pruébalo

```bash
pip install -r requirements.txt
python generar_datos.py      # crea 50 facturas PDF inventadas en data/
python procesar.py           # → salida/contabilidad.xlsx
pytest                       # comprueba que lee bien las 50 y detecta todas las incidencias
```

Con tus propios archivos:

```bash
python procesar.py mis_facturas/ --pedidos pedidos.csv --proveedores proveedores.csv -o contabilidad.xlsx
```

## Los datos de prueba

`generar_datos.py` crea 50 facturas de 6 proveedores **inventados**, cada uno con su propio diseño: una factura clásica, una con cabecera de color, una en inglés con decimales con punto, una con recuadro, una de catering con IVA del 10 % y la de una autónoma con retención de IRPF. Los nombres de archivo son caóticos a propósito (`scan_004.pdf`, `FW_factura_031.pdf`…), como en una bandeja de entrada real.

Entre ellas hay incidencias escondidas a propósito (3 duplicadas, 3 con importe distinto al pedido, 1 sin pedido, 1 con un pedido que no existe y 1 con la suma mal hecha), y los tests comprueban que se detectan todas y ninguna más.

**Todos los datos son ficticios**: empresas, CIF, personas e importes.

## Estructura

```
facturas/leer.py      PDF → campos (CIF, nº, fecha, pedido, base, IVA, IRPF, total)
facturas/validar.py   duplicadas, descuadres y cruce con pedidos
facturas/excel.py     Excel con resumen, registro, asientos e incidencias
procesar.py           línea de comandos
generar_datos.py      las 50 facturas de prueba
demo/hacer_video.py   el vídeo de arriba, generado a partir de una ejecución real
```

Hecho por [José Candon Rubio](https://josecrub.com) · Python, pdfplumber, openpyxl.
