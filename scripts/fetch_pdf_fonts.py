# -*- coding: utf-8 -*-
"""Descarga DejaVu para reportes PDF (Render no siempre incluye fuentes TTF)."""
from __future__ import annotations

import urllib.request
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent / "app" / "fonts"
FONTS = (
    (
        "DejaVuSans.ttf",
        "https://cdn.jsdelivr.net/gh/dejavu-fonts/dejavu-fonts@version_2_37/ttf/DejaVuSans.ttf",
    ),
    (
        "DejaVuSans-Bold.ttf",
        "https://cdn.jsdelivr.net/gh/dejavu-fonts/dejavu-fonts@version_2_37/ttf/DejaVuSans-Bold.ttf",
    ),
)


def main() -> None:
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for name, url in FONTS:
        target = FONT_DIR / name
        if target.exists() and target.stat().st_size > 10_000:
            ok += 1
            continue
        try:
            print(f"Descargando {name}...")
            urllib.request.urlretrieve(url, target)
            print(f"  -> {target} ({target.stat().st_size} bytes)")
            ok += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  AVISO: no se pudo descargar {name}: {exc}")
    if ok == 0:
        print("AVISO: PDF usará fuentes del sistema o texto simplificado.")


if __name__ == "__main__":
    main()