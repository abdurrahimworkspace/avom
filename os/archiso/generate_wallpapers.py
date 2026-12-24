#!/usr/bin/env python3
"""
Generate 4 original, copyright-free 1920x1080 PNG wallpapers for AVOM OS
in pure Python stdlib (zlib + struct + math), anchored to AVOM's Continuum Gate
geometry and dark sovereign surface presets.
"""

from __future__ import annotations

import math
import os
import struct
import zlib
from pathlib import Path

WIDTH = 1920
HEIGHT = 1080


def write_png(path: Path, width: int, height: int, rgb_buf: bytearray) -> None:
    stride = width * 3
    raw = bytearray((stride + 1) * height)
    for y in range(height):
        dst_off = y * (stride + 1)
        src_off = y * stride
        raw[dst_off] = 0
        raw[dst_off + 1 : dst_off + 1 + stride] = rgb_buf[src_off : src_off + stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png += chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(png))


def _clamp(v: float) -> int:
    if v <= 0.0:
        return 0
    if v >= 255.0:
        return 255
    return int(v)


def _ridge(x_norm: float, base: float, amps: list[tuple[float, float, float]]) -> float:
    h = base
    for amp, freq, phase in amps:
        h += amp * math.sin(x_norm * freq + phase)
    # Crisp faceted peaks near center + side slopes
    h -= 0.045 * math.exp(-((x_norm - 0.5) / 0.22) ** 2)
    return max(0.25, min(0.96, h))


def _point_in_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0.0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def render_wallpaper(
    out_path: Path,
    sky_top: tuple[int, int, int],
    sky_bot: tuple[int, int, int],
    glow1: tuple[int, int, int],
    glow2: tuple[int, int, int],
    mount1: tuple[int, int, int],
    mount2: tuple[int, int, int],
    mount3: tuple[int, int, int],
    emblem_color: tuple[int, int, int],
    seed_shift: float,
    eclipse_ring: bool = False,
    stars: bool = True,
) -> None:
    buf = bytearray(WIDTH * HEIGHT * 3)

    # Precompute 3 mountain silhouettes across X
    ridge1_y = [
        int(
            HEIGHT
            * _ridge(
                x / WIDTH,
                0.60,
                [
                    (0.055, 6.2, 0.4 + seed_shift),
                    (0.032, 13.5, 1.8 + seed_shift),
                    (0.014, 29.0, 2.7),
                ],
            )
        )
        for x in range(WIDTH)
    ]
    ridge2_y = [
        int(
            HEIGHT
            * _ridge(
                x / WIDTH,
                0.70,
                [
                    (0.048, 5.4, 2.1 + seed_shift),
                    (0.024, 15.0, 0.7),
                    (0.010, 34.0, 1.3),
                ],
            )
        )
        for x in range(WIDTH)
    ]
    ridge3_y = [
        int(
            HEIGHT
            * _ridge(
                x / WIDTH,
                0.81,
                [
                    (0.038, 4.1, 3.3 + seed_shift),
                    (0.018, 11.2, 2.4),
                    (0.007, 25.0, 0.5),
                ],
            )
        )
        for x in range(WIDTH)
    ]

    # Precompute x-factors for dual radial glow & subtle aurora wave
    cx1, cy1, rx1, ry1 = WIDTH * 0.50, HEIGHT * 0.38, WIDTH * 0.42, HEIGHT * 0.34
    cx2, cy2, rx2, ry2 = WIDTH * 0.28, HEIGHT * 0.24, WIDTH * 0.34, HEIGHT * 0.28
    gx1_x = [((x - cx1) / rx1) ** 2 for x in range(WIDTH)]
    gx2_x = [((x - cx2) / rx2) ** 2 for x in range(WIDTH)]
    aurora_y = [0.34 + 0.05 * math.sin((x / WIDTH) * 7.5 + seed_shift) for x in range(WIDTH)]

    # Render sky + aurora + mountain silhouettes
    for y in range(HEIGHT):
        ty = y / (HEIGHT - 1)
        # Smooth sky vertical gradient
        base_r = sky_top[0] + (sky_bot[0] - sky_top[0]) * (ty ** 0.85)
        base_g = sky_top[1] + (sky_bot[1] - sky_top[1]) * (ty ** 0.85)
        base_b = sky_top[2] + (sky_bot[2] - sky_top[2]) * (ty ** 0.85)

        gy1 = ((y - cy1) / ry1) ** 2
        gy2 = ((y - cy2) / ry2) ** 2
        row_off = y * WIDTH * 3

        for x in range(WIDTH):
            r = base_r
            g = base_g
            b = base_b

            d1 = gx1_x[x] + gy1
            if d1 < 2.6:
                w1 = math.exp(-d1 * 1.45) * 0.58
                r += glow1[0] * w1
                g += glow1[1] * w1
                b += glow1[2] * w1

            d2 = gx2_x[x] + gy2
            if d2 < 2.4:
                w2 = math.exp(-d2 * 1.6) * 0.38
                r += glow2[0] * w2
                g += glow2[1] * w2
                b += glow2[2] * w2

            # Subtle ribbon glow along horizon/aurora
            ad = abs(ty - aurora_y[x])
            if ad < 0.16:
                aw = math.exp(-((ad / 0.075) ** 2)) * 0.18
                r += glow1[0] * aw
                g += glow1[1] * aw
                b += glow1[2] * aw

            # Layered mountains (far -> mid -> near) with subtle atmospheric mist blend
            if y >= ridge1_y[x]:
                mist = max(0.0, min(1.0, (y - ridge1_y[x]) / (HEIGHT * 0.25)))
                f = 0.72 + 0.28 * mist
                r = r * (1.0 - f) + mount1[0] * f
                g = g * (1.0 - f) + mount1[1] * f
                b = b * (1.0 - f) + mount1[2] * f
            if y >= ridge2_y[x]:
                r, g, b = mount2[0], mount2[1], mount2[2]
            if y >= ridge3_y[x]:
                r, g, b = mount3[0], mount3[1], mount3[2]

            idx = row_off + x * 3
            buf[idx] = _clamp(r)
            buf[idx + 1] = _clamp(g)
            buf[idx + 2] = _clamp(b)

    # Pinpoint deterministic stars in upper sky only (above ridge1)
    if stars:
        s_state = int(1337 + seed_shift * 997)
        for _ in range(140):
            s_state = (s_state * 1103515245 + 12345) & 0x7FFFFFFF
            sx = 20 + (s_state % (WIDTH - 40))
            s_state = (s_state * 1103515245 + 12345) & 0x7FFFFFFF
            sy = 20 + (s_state % int(HEIGHT * 0.56))
            if sy + 3 < ridge1_y[sx]:
                bright = 0.35 + ((s_state >> 16) % 55) / 100.0
                for dy, dx, fall in ((0, 0, 1.0), (-1, 0, 0.35), (1, 0, 0.35), (0, -1, 0.35), (0, 1, 0.35)):
                    px, py = sx + dx, sy + dy
                    if 0 <= px < WIDTH and 0 <= py < HEIGHT:
                        idx = (py * WIDTH + px) * 3
                        a = bright * fall
                        buf[idx] = _clamp(buf[idx] * (1 - a) + 245 * a)
                        buf[idx + 1] = _clamp(buf[idx + 1] * (1 - a) + 245 * a)
                        buf[idx + 2] = _clamp(buf[idx + 2] * (1 - a) + 255 * a)

    # Optional subtle Eclipse Halo (for Champagne Eclipse preset)
    ex, ey, er = WIDTH // 2, int(HEIGHT * 0.36), 135
    if eclipse_ring:
        y0, y1 = max(0, ey - er - 40), min(HEIGHT, ey + er + 40)
        x0, x1 = max(0, ex - er - 40), min(WIDTH, ex + er + 40)
        for y in range(y0, y1):
            row_off = y * WIDTH * 3
            for x in range(x0, x1):
                if y >= ridge2_y[x]:
                    continue
                dist = abs(math.hypot(x - ex, y - ey) - er)
                if dist < 24.0:
                    a = math.exp(-((dist / 4.8) ** 2)) * 0.45
                    idx = row_off + x * 3
                    buf[idx] = _clamp(buf[idx] + emblem_color[0] * a)
                    buf[idx + 1] = _clamp(buf[idx + 1] + emblem_color[1] * a)
                    buf[idx + 2] = _clamp(buf[idx + 2] + emblem_color[2] * a)

    # Subtle geometric Continuum Gate emblem watermark centered above horizon
    ecx, ecy = WIDTH // 2, int(HEIGHT * 0.36)
    segs = [
        (ecx - 64, ecy - 10, ecx, ecy - 74),
        (ecx, ecy - 74, ecx + 64, ecy - 10),
        (ecx - 64, ecy + 10, ecx, ecy + 74),
        (ecx, ecy + 74, ecx + 64, ecy + 10),
        (ecx - 36, ecy, ecx + 36, ecy),
    ]
    x0, x1 = ecx - 80, ecx + 81
    y0, y1 = ecy - 86, ecy + 87
    for y in range(y0, y1):
        row_off = y * WIDTH * 3
        for x in range(x0, x1):
            md = min(_point_in_segment_dist(x, y, a, b, c, d) for a, b, c, d in segs)
            # Center 6-point crest spark
            cd = math.hypot(x - ecx, y - ecy)
            if md < 5.0 or cd < 10.0:
                a_line = max(0.0, 1.0 - abs(md - 0.0) / 3.8) * 0.22
                a_core = max(0.0, 1.0 - cd / 10.0) * 0.28
                a = max(a_line, a_core)
                if a > 0.0:
                    idx = row_off + x * 3
                    buf[idx] = _clamp(buf[idx] * (1 - a) + emblem_color[0] * a)
                    buf[idx + 1] = _clamp(buf[idx + 1] * (1 - a) + emblem_color[1] * a)
                    buf[idx + 2] = _clamp(buf[idx + 2] * (1 - a) + emblem_color[2] * a)

    write_png(out_path, WIDTH, HEIGHT, buf)
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


def main() -> int:
    out_dir = Path(__file__).resolve().parent / "airootfs" / "usr" / "share" / "backgrounds" / "avom"
    render_wallpaper(
        out_dir / "01-astral-horizon.png",
        sky_top=(7, 8, 15),
        sky_bot=(22, 16, 46),
        glow1=(167, 139, 250),
        glow2=(76, 29, 149),
        mount1=(18, 17, 34),
        mount2=(12, 12, 22),
        mount3=(7, 8, 14),
        emblem_color=(167, 139, 250),
        seed_shift=0.0,
    )
    render_wallpaper(
        out_dir / "02-obsidian-monolith.png",
        sky_top=(8, 9, 11),
        sky_bot=(28, 31, 38),
        glow1=(200, 208, 224),
        glow2=(95, 102, 118),
        mount1=(26, 28, 33),
        mount2=(16, 18, 21),
        mount3=(9, 10, 12),
        emblem_color=(245, 245, 243),
        seed_shift=1.9,
        stars=False,
    )
    render_wallpaper(
        out_dir / "03-glacier-nebula.png",
        sky_top=(6, 11, 18),
        sky_bot=(14, 34, 54),
        glow1=(125, 211, 252),
        glow2=(14, 116, 144),
        mount1=(14, 29, 42),
        mount2=(9, 19, 29),
        mount3=(6, 11, 17),
        emblem_color=(125, 211, 252),
        seed_shift=3.4,
    )
    render_wallpaper(
        out_dir / "04-champagne-eclipse.png",
        sky_top=(11, 9, 8),
        sky_bot=(34, 25, 16),
        glow1=(212, 175, 106),
        glow2=(120, 74, 36),
        mount1=(28, 22, 17),
        mount2=(18, 14, 11),
        mount3=(10, 9, 8),
        emblem_color=(212, 175, 106),
        seed_shift=5.1,
        eclipse_ring=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
