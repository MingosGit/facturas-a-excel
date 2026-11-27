"""Genera demo/demo.mp4 (1080x1080) y demo/demo.gif a partir de una ejecución real.

Necesita pdftoppm y ffmpeg instalados.  Uso:  python demo/hacer_video.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from facturas import cargar_pedidos, cargar_proveedores, leer_pdf, validar  # noqa: E402

S, FPS = 1080, 30
FONDO, TARJETA, TEXTO, GRIS = (13, 17, 28), (24, 31, 48), (241, 245, 249), (148, 163, 184)
VERDE, ROJO, AZUL, AMARILLO = (52, 211, 153), (248, 113, 113), (96, 165, 250), (251, 191, 36)
F = "/usr/share/fonts/opentype/inter/Inter-{}.otf"


def fuente(peso: str, tam: int):
    try:
        return ImageFont.truetype(F.format(peso), tam)
    except OSError:
        return ImageFont.truetype("DejaVuSans.ttf", tam)


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def centrado(d: ImageDraw.ImageDraw, y, txt, f, color=TEXTO):
    w = d.textlength(txt, font=f)
    d.text(((S - w) / 2, y), txt, font=f, fill=color)


def main():
    datos = RAIZ / "data"
    inicio = time.perf_counter()
    prov = cargar_proveedores(datos / "proveedores.csv")
    ped = cargar_pedidos(datos / "pedidos.csv")
    pdfs = sorted((datos / "facturas").glob("*.pdf"))
    res = validar([leer_pdf(p, set(prov)) for p in pdfs], prov, ped)
    segundos = time.perf_counter() - inicio

    tmp = Path(tempfile.mkdtemp())
    thumbs = {}
    for p in pdfs:
        subprocess.run(["pdftoppm", "-png", "-r", "30", "-singlefile", str(p), str(tmp / p.stem)], check=True)
        im = Image.open(tmp / f"{p.stem}.png").convert("RGB")
        thumbs[p.name] = im.crop((0, 0, im.width, int(im.height * 0.55)))  # parte de arriba, la que se lee

    frames: list[Image.Image] = []
    tit, sub, peq, mono = fuente("Bold", 64), fuente("Medium", 34), fuente("Regular", 26), fuente("Medium", 24)

    def lienzo():
        im = Image.new("RGB", (S, S), FONDO)
        return im, ImageDraw.Draw(im)

    # Escena 1: mosaico de 50 facturas
    tw, th = 96, 75
    pos = [(60 + (i % 10) * (tw + 0), 300 + (i // 10) * (th + 22)) for i in range(50)]
    for k in range(int(3.5 * FPS)):
        im, d = lienzo()
        centrado(d, 110, "50 facturas PDF", tit)
        centrado(d, 195, "6 proveedores · 6 formatos distintos", sub, GRIS)
        for i, p in enumerate(pdfs):
            a = ease((k - i * 1.2) / 10)
            if a <= 0:
                continue
            t = thumbs[p.name].resize((tw - 8, th))
            y = pos[i][1] + int((1 - a) * 40)
            im.paste(t, (pos[i][0] + 4, y))
        frames.append(im)
    mosaico = frames[-1]

    # Escena 2: la pregunta
    for k in range(int(2.8 * FPS)):
        im = Image.blend(mosaico, Image.new("RGB", (S, S), FONDO), 0.82 * ease(k / 15))
        d = ImageDraw.Draw(im)
        a = ease((k - 8) / 12)
        if a > 0:
            centrado(d, 430, "¿Cuánto tardas en pasarlas", fuente("Bold", 58), tuple(int(c * a) for c in TEXTO))
            centrado(d, 505, "a mano al ERP?", fuente("Bold", 58), tuple(int(c * a) for c in AMARILLO))
        frames.append(im)

    # Escena 3: cada PDF vuela a la tabla
    orden = sorted(res, key=lambda r: r.datos.archivo)
    filas_vis, alto_fila, y0 = 15, 44, 230
    tiempos = []
    t = 0.0
    for i in range(len(orden)):
        dur = 0.55 if i < 4 else (0.22 if i < 12 else 0.09)
        tiempos.append((t, dur))
        t += dur
    total_frames = int((t + 0.8) * FPS)
    for k in range(total_frames):
        ahora = k / FPS
        im, d = lienzo()
        hechas = sum(1 for (st, du) in tiempos if ahora >= st + du)
        d.text((60, 60), "Leyendo facturas…", font=fuente("Bold", 44), fill=TEXTO)
        d.text((60, 120), f"{hechas}/50", font=fuente("Bold", 40), fill=AZUL)
        rev = sum(1 for r in orden[:hechas] if not r.ok)
        d.text((260, 128), f"✓ {hechas - rev}   ⚠ {rev}", font=fuente("Medium", 32), fill=GRIS)
        # cabecera de la tabla
        x_cols = [60, 430, 640, 860]
        d.rounded_rectangle((40, y0 - 50, S - 40, y0 - 8), 10, fill=TARJETA)
        for x, c in zip(x_cols, ["Proveedor", "Nº factura", "Total", "Estado"]):
            d.text((x, y0 - 43), c, font=fuente("Bold", 24), fill=GRIS)
        primero = max(0, hechas - filas_vis)
        for j, r in enumerate(orden[primero:hechas]):
            y = y0 + j * alto_fila
            dd = r.datos
            nombre = r.proveedor.replace(" S.L.", "").replace(" S.A.", "")[:24]
            d.text((x_cols[0], y), nombre, font=peq, fill=TEXTO)
            d.text((x_cols[1], y), dd.numero or "?", font=mono, fill=TEXTO)
            d.text((x_cols[2], y), eur(dd.total or 0), font=mono, fill=TEXTO)
            col, txt = (VERDE, "OK") if r.ok else (ROJO, "REVISAR")
            d.rounded_rectangle((x_cols[3], y - 2, x_cols[3] + (70 if r.ok else 140), y + 32), 8, outline=col, width=2)
            d.text((x_cols[3] + 12, y + 1), txt, font=fuente("Bold", 22), fill=col)
        # PDF en vuelo
        for idx, (st, du) in enumerate(tiempos):
            if st <= ahora < st + du:
                a = ease((ahora - st) / du)
                th_im = thumbs[orden[idx].datos.archivo].resize((260, 200))
                th_im = th_im.resize((int(260 * (1 - 0.7 * a)) + 1, int(200 * (1 - 0.7 * a)) + 1))
                destino_y = y0 + min(idx, filas_vis - 1) * alto_fila
                x = int(380 + (60 - 380) * a) if a < 1 else 60
                y = int(820 + (destino_y - 820) * a)
                im.paste(th_im, (x + int(200 * a), y))
        frames.append(im)

    # Escena 4: resultado
    ok = sum(r.ok for r in res)
    tipos = Counter(t for r in res for t, _ in r.incidencias)
    nombres = {"duplicada": "duplicadas", "importe_distinto_pedido": "importe distinto al pedido",
               "sin_pedido": "sin pedido", "pedido_inexistente": "pedido que no existe",
               "descuadre_aritmetico": "con la suma mal hecha"}
    for k in range(int(5.5 * FPS)):
        im, d = lienzo()
        a = ease(k / 12)
        centrado(d, 90, "50 facturas en", sub, GRIS)
        centrado(d, 140, f"{segundos:.1f} segundos".replace(".", ","), fuente("Bold", 120), AMARILLO)
        if k > 18:
            d.rounded_rectangle((90, 340, 520, 520), 20, fill=TARJETA)
            d.text((120, 360), str(ok), font=fuente("Bold", 90), fill=VERDE)
            d.text((120, 470), "listas para contabilizar", font=peq, fill=TEXTO)
            d.rounded_rectangle((560, 340, 990, 520), 20, fill=TARJETA)
            d.text((590, 360), str(len(res) - ok), font=fuente("Bold", 90), fill=ROJO)
            d.text((590, 470), "para revisar", font=peq, fill=TEXTO)
        for j, (tipo, n) in enumerate(tipos.most_common()):
            if k > 30 + j * 6:
                d.text((120, 580 + j * 52), f"⚠  {n} {nombres.get(tipo, tipo)}", font=fuente("Medium", 34), fill=TEXTO)
        frames.append(im)

    # Escena 5: cierre
    for k in range(int(4.5 * FPS)):
        im, d = lienzo()
        centrado(d, 230, "Y sale un Excel con:", fuente("Bold", 54))
        items = ["Registro de facturas", "Asientos contables que cuadran", "Lista de incidencias"]
        for j, it in enumerate(items):
            if k > 8 + j * 8:
                centrado(d, 350 + j * 70, "✓  " + it, fuente("Medium", 40), VERDE)
        if k > 40:
            centrado(d, 660, "Python · datos inventados · código en GitHub", peq, GRIS)
            centrado(d, 720, "github.com/MingosGit/facturas-a-excel", fuente("Medium", 30), AZUL)
            centrado(d, 830, "josecrub.com", fuente("Bold", 44), TEXTO)
            centrado(d, 895, "josecandonrubio@gmail.com", fuente("Medium", 32), GRIS)
        frames.append(im)

    salida = RAIZ / "demo"
    for i, fr in enumerate(frames):
        fr.save(tmp / f"f{i:05d}.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(tmp / "f%05d.png"),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    str(salida / "demo.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(salida / "demo.mp4"), "-vf",
                    "fps=12,scale=540:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse",
                    str(salida / "demo.gif")], check=True)
    print(f"{len(frames)} fotogramas · {len(frames) / FPS:.1f} s → {salida / 'demo.mp4'}")


if __name__ == "__main__":
    main()
