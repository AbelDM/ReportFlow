"""Generador automático de los íconos de ReportFlow (.ico y .png).

Crea una identidad visual moderna en alta resolución:
- Fondo redondeado en azul oscuro (#1E3A5F) con profundidad sutil.
- Silueta de documento/informe en blanco con esquina doblada.
- Barras de progreso/contenido y sello de verificación en celeste (#38BDF8).
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ICON_SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

PRIMARY_NAVY = (30, 58, 95, 255)        # #1E3A5F
DEEP_NAVY = (20, 42, 72, 255)           # #142A48
BORDER_NAVY = (48, 86, 134, 255)        # #305686
DOC_WHITE = (255, 255, 255, 255)        # #FFFFFF
DOC_FOLD = (203, 213, 225, 255)         # #CBD5E1
DOC_SHADOW = (12, 26, 46, 95)
LINE_MUTED = (148, 163, 184, 255)       # #94A3B8
ACCENT_SKY = (56, 189, 248, 255)        # #38BDF8
ACCENT_SKY_DARK = (14, 165, 233, 255)   # #0EA5E9


def _lerp_color(c1: tuple[int, int, int, int], c2: tuple[int, int, int, int], t: float) -> tuple[int, int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
        int(c1[3] + (c2[3] - c1[3]) * t),
    )


def render_master_icon(size: int = 1024) -> Image.Image:
    """Renderiza el ícono maestro en alta resolución para un antialiasing limpio."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # 1. Fondo con degradado vertical en azul oscuro recortado con esquinas redondeadas.
    margin = int(size * 0.05)
    radius = int(size * 0.22)
    gradient = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad_draw = ImageDraw.Draw(gradient)
    for y in range(margin, size - margin):
        t = (y - margin) / max(1, (size - 2 * margin))
        color = _lerp_color(PRIMARY_NAVY, DEEP_NAVY, t)
        grad_draw.line([(margin, y), (size - margin, y)], fill=color)

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=radius,
        fill=255,
    )
    img.paste(gradient, (0, 0), mask)

    draw = ImageDraw.Draw(img)
    # Borde sutil para contraste sobre temas oscuros y claros de Windows.
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=radius,
        outline=BORDER_NAVY,
        width=max(4, int(size * 0.012)),
    )

    # 2. Silueta del documento blanco con esquina superior derecha doblada.
    doc_left = int(size * 0.24)
    doc_top = int(size * 0.17)
    doc_right = int(size * 0.72)
    doc_bottom = int(size * 0.82)
    fold = int(size * 0.13)
    shadow_offset = int(size * 0.025)

    doc_polygon = [
        (doc_left, doc_top),
        (doc_right - fold, doc_top),
        (doc_right, doc_top + fold),
        (doc_right, doc_bottom),
        (doc_left, doc_bottom),
    ]
    shadow_polygon = [(x + shadow_offset, y + shadow_offset) for x, y in doc_polygon]
    draw.polygon(shadow_polygon, fill=DOC_SHADOW)
    draw.polygon(doc_polygon, fill=DOC_WHITE)

    # Doblez de la esquina superior derecha.
    fold_polygon = [
        (doc_right - fold, doc_top),
        (doc_right, doc_top + fold),
        (doc_right - fold, doc_top + fold),
    ]
    draw.polygon(fold_polygon, fill=DOC_FOLD)

    # 3. Barras de informe y progreso dentro del documento.
    bar_x = doc_left + int(size * 0.07)
    bar_h = int(size * 0.036)
    bar_r = bar_h // 2

    # Encabezado celeste destacado
    draw.rounded_rectangle(
        [bar_x, doc_top + int(size * 0.11), bar_x + int(size * 0.18), doc_top + int(size * 0.11) + bar_h],
        radius=bar_r,
        fill=ACCENT_SKY,
    )
    # Líneas de contenido
    line_specs = [
        (0.22, 0.34, PRIMARY_NAVY),
        (0.31, 0.30, LINE_MUTED),
        (0.40, 0.24, ACCENT_SKY),
        (0.49, 0.19, LINE_MUTED),
    ]
    for y_rel, w_rel, color in line_specs:
        y0 = doc_top + int(size * y_rel)
        draw.rounded_rectangle(
            [bar_x, y0, bar_x + int(size * w_rel), y0 + bar_h],
            radius=bar_r,
            fill=color,
        )

    # 4. Insignia circular de verificación en celeste (#38BDF8) en esquina inferior derecha.
    badge_cx = int(size * 0.70)
    badge_cy = int(size * 0.72)
    badge_r = int(size * 0.165)

    # Anillo de separación con el fondo
    ring_r = badge_r + int(size * 0.022)
    draw.ellipse(
        [badge_cx - ring_r, badge_cy - ring_r, badge_cx + ring_r, badge_cy + ring_r],
        fill=DEEP_NAVY,
    )
    draw.ellipse(
        [badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r],
        fill=ACCENT_SKY,
        outline=ACCENT_SKY_DARK,
        width=max(3, int(size * 0.008)),
    )

    # Trazo de check blanco centrado en la insignia.
    p1 = (badge_cx - int(badge_r * 0.44), badge_cy + int(badge_r * 0.02))
    p2 = (badge_cx - int(badge_r * 0.10), badge_cy + int(badge_r * 0.36))
    p3 = (badge_cx + int(badge_r * 0.48), badge_cy - int(badge_r * 0.30))
    check_w = max(8, int(size * 0.042))
    draw.line([p1, p2, p3], fill=DOC_WHITE, width=check_w, joint="curve")
    # Remates circulares suaves en los extremos del check
    cap_r = check_w // 2
    for px, py in (p1, p2, p3):
        draw.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=DOC_WHITE)

    return img


def generate_icons(output_dir: Path | str | None = None) -> tuple[Path, Path]:
    """Genera assets/app_icon.ico y assets/app_icon.png y devuelve sus rutas."""
    if output_dir is None:
        assets_dir = Path(__file__).resolve().parent.parent / "assets"
    else:
        assets_dir = Path(output_dir)

    assets_dir.mkdir(parents=True, exist_ok=True)
    master = render_master_icon(1024)

    png_path = assets_dir / "app_icon.png"
    ico_path = assets_dir / "app_icon.ico"

    png_256 = master.resize((256, 256), Image.Resampling.LANCZOS)
    png_256.save(png_path, format="PNG")

    master.save(ico_path, format="ICO", sizes=ICON_SIZES)
    return ico_path, png_path


if __name__ == "__main__":
    ico, png = generate_icons()
    print(f"Íconos generados correctamente:\n- {ico}\n- {png}")
