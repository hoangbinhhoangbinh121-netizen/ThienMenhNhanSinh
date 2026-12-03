"""Sinh bộ emoji pixel-art (16×16 → PNG 128×128) cho mọi tính năng và thế giới. Không cần thư viện ngoài.
Chạy:  python scripts/legacy_generate_emojis.py     →  assets/emojis_procedural/tm_*.png + manifest.json + preview.png (preview cần Pillow, tuỳ chọn)"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

N, SCALE = 16, 8
OUT = Path(__file__).resolve().parents[1] / "assets" / "emojis_procedural"  # bản vẽ bằng code (dự phòng) – KHÔNG ghi đè bộ emoji chính

PAL = dict(K="#1a1a2e", W="#f4f1e8", Y="#f5c542", Y2="#c98f1c", R="#e0443e", R2="#9e2a2b", G="#4cc66b", G2="#2d8a4a", B="#4aa3e8", B2="#2a6bb0",
           C="#7df0f0", C2="#2aa6b8", P="#9b5de5", P2="#5f3a9e", O="#f08a24", N="#8b5a2b", N2="#5a3a1a", S="#c9d1d9", S2="#7d8a99", D="#3a3f4b",
           M="#ff8fb1", T="#ead9a0", T2="#c9a86b", V="#12122a")


def rgb(c: str) -> tuple[int, int, int, int]:
    c = PAL.get(c, c).lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255


class Canvas:
    def __init__(self) -> None:
        self.p: list[list[tuple | None]] = [[None] * N for _ in range(N)]

    def px(self, x: int, y: int, c: str | None) -> None:
        if 0 <= x < N and 0 <= y < N:
            self.p[y][x] = rgb(c) if c else None

    def rect(self, x0, y0, x1, y1, c) -> None:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.px(x, y, c)

    def disc(self, cx, cy, r, c) -> None:
        for y in range(N):
            for x in range(N):
                if (x + .5 - cx) ** 2 + (y + .5 - cy) ** 2 <= r * r:
                    self.px(x, y, c)

    def poly(self, pts, c) -> None:
        for y in range(N):
            for x in range(N):
                px, py, inside, j = x + .5, y + .5, False, len(pts) - 1
                for i in range(len(pts)):
                    xi, yi, xj, yj = *pts[i], *pts[j]
                    if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi:
                        inside = not inside
                    j = i
                if inside:
                    self.px(x, y, c)

    def line(self, x0, y0, x1, y1, c, w=1) -> None:
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for i in range(steps + 1):
            t = i / steps
            x, y = round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t)
            for dx in range(w):
                for dy in range(w):
                    self.px(x + dx, y + dy, c)

    def outline(self, c="K") -> None:
        src = [row[:] for row in self.p]
        for y in range(N):
            for x in range(N):
                if src[y][x] is None and any(0 <= x + dx < N and 0 <= y + dy < N and src[y + dy][x + dx] is not None
                                             for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    self.p[y][x] = rgb(c)


def png(rows: list[list[tuple]], scale: int) -> bytes:
    h, w = len(rows) * scale, len(rows[0]) * scale
    raw = bytearray()
    for row in rows:
        line = bytearray([0])
        for p in row:
            line += bytes(p) * scale
        raw += bytes(line) * scale
    def chunk(t: bytes, d: bytes) -> bytes:
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


# ═════════════════════════════ ICONS ═════════════════════════════
ICONS: dict[str, callable] = {}
LABELS: dict[str, str] = {}


def icon(name: str, label: str):
    def deco(fn):
        ICONS[name] = fn
        LABELS[name] = label
        return fn
    return deco


@icon("linh_thach", "Linh Thạch")
def _(c):
    c.poly([(8, 1.5), (13, 5), (13, 10), (8, 14.5), (3, 10), (3, 5)], "C2")
    c.poly([(8, 1.5), (3, 5), (3, 10), (8, 8)], "C")
    c.poly([(8, 8), (13, 10), (8, 14.5)], "B2")
    c.px(5, 4, "W"); c.px(4, 5, "W"); c.px(5, 5, "W")


@icon("tang_kinh_cac", "Tàng Kinh Các")
def _(c):
    c.rect(3, 2, 12, 12, "R"); c.rect(3, 2, 4, 12, "R2"); c.rect(13, 3, 13, 13, "W"); c.rect(4, 13, 13, 13, "W")
    for x, y in ((8, 5), (7, 6), (8, 6), (9, 6), (8, 7), (8, 8), (7, 9), (9, 9)):
        c.px(x, y, "Y")


@icon("than_thong", "Thần Thông")
def _(c):
    c.poly([(10, 0.8), (3.5, 9), (7.5, 9), (5.5, 15.2), (12.8, 6.3), (8.5, 6.3), (11.5, 0.8)], "Y")
    c.poly([(10, 0.8), (7, 5), (9, 5)], "W")
    c.poly([(5.5, 15.2), (7, 10), (9, 8)], "O")


@icon("van_bao_cac", "Vạn Bảo Các")
def _(c):
    c.rect(2, 6, 13, 13, "N"); c.rect(2, 3, 13, 6, "N"); c.rect(3, 2, 12, 2, "N")
    c.rect(2, 7, 13, 7, "Y2"); c.rect(2, 6, 13, 6, "N2"); c.rect(6, 3, 6, 13, "Y"); c.rect(9, 3, 9, 13, "Y")
    c.rect(7, 7, 8, 9, "Y"); c.px(7, 8, "K"); c.px(8, 8, "K")
    c.px(4, 1, "Y"); c.px(11, 1, "W")


@icon("the_chat", "Thể Chất")
def _(c):
    c.disc(5, 5.5, 3.2, "R"); c.disc(10.5, 5.5, 3.2, "R"); c.poly([(2, 6.5), (13.8, 6.5), (7.9, 14)], "R")
    c.px(4, 4, "M"); c.px(5, 4, "M"); c.px(4, 5, "M"); c.px(11, 9, "R2"); c.px(10, 10, "R2"); c.px(9, 11, "R2")


@icon("di_san", "Di Sản")
def _(c):
    c.rect(4, 3, 11, 12, "T"); c.rect(3, 1, 12, 3, "T2"); c.rect(3, 12, 12, 14, "T2")
    for y in (5, 7, 9):
        c.rect(5, y, 10 - (y // 4 - 1), y, "N")
    c.px(3, 2, "N2"); c.px(12, 13, "N2"); c.poly([(9, 10), (13, 10), (13, 15), (11, 13), (9, 15)], "R")


@icon("luan_hoi", "Luân Hồi")
def _(c):
    R, cx, cy = 6.6, 8, 8
    for y in range(N):
        for x in range(N):
            dx, dy = x + .5 - cx, y + .5 - cy
            if dx * dx + dy * dy > R * R:
                continue
            col = "W" if dx >= 0 else "D"
            if dx * dx + (dy + R / 2) ** 2 <= (R / 2) ** 2:
                col = "W"
            if dx * dx + (dy - R / 2) ** 2 <= (R / 2) ** 2:
                col = "D"
            if dx * dx + (dy + R / 2) ** 2 <= 1.3:
                col = "D"
            if dx * dx + (dy - R / 2) ** 2 <= 1.3:
                col = "W"
            c.px(x, y, col)


@icon("ngoai_gioi", "Ngoại Giới")
def _(c):
    c.disc(8, 8, 7, "P2"); c.disc(8, 8, 5.2, "P"); c.disc(8, 8, 3.4, "V")
    for x, y in ((7, 6), (9, 8), (6, 9), (8, 7)):
        c.px(x, y, "W")
    c.px(3, 3, "C"); c.px(12, 12, "C")


@icon("nhan_sinh", "Nhân Sinh")
def _(c):
    c.rect(3, 1, 12, 2, "N"); c.rect(3, 13, 12, 14, "N")
    c.poly([(4, 3), (12, 3), (8.8, 7.8), (12, 13), (4, 13), (7.2, 7.8)], "C")
    c.poly([(5.5, 3), (10.5, 3), (8, 6)], "Y"); c.poly([(4.5, 13), (11.5, 13), (10, 10.5), (6, 10.5)], "Y")


@icon("the_gioi", "Thế Giới")
def _(c):
    c.disc(8, 8, 6.7, "B"); c.disc(5.5, 6, 2.2, "G"); c.disc(10, 10, 2.7, "G"); c.disc(10.5, 5, 1.4, "G"); c.px(6, 10, "G")
    c.px(4, 4, "W"); c.px(5, 3, "W"); c.px(11, 11, "B2"); c.px(12, 9, "B2")


@icon("admin", "Quản trị")
def _(c):
    c.disc(8, 8, 5, "S")
    for r in ((7, 1, 8, 3), (7, 12, 8, 14), (1, 7, 3, 8), (12, 7, 14, 8), (2, 2, 4, 4), (11, 2, 13, 4), (2, 11, 4, 13), (11, 11, 13, 13)):
        c.rect(*r, "S2")
    c.disc(8, 8, 4.6, "S"); c.disc(8, 8, 2.2, "D"); c.px(5, 5, "W"); c.px(6, 5, "W")


@icon("thanh_tuu", "Thành tựu")
def _(c):
    c.poly([(3.5, 2), (12.5, 2), (12, 8), (8, 11), (4, 8)], "Y"); c.rect(1, 3, 3, 4, "Y2"); c.rect(1, 3, 2, 6, "Y2"); c.rect(13, 3, 14, 6, "Y2"); c.rect(12, 3, 14, 4, "Y2")
    c.rect(7, 10, 8, 12, "Y2"); c.rect(5, 13, 10, 14, "N"); c.px(5, 3, "W"); c.px(5, 4, "W"); c.px(8, 5, "O"); c.px(7, 5, "O")


@icon("danh_hieu", "Danh hiệu")
def _(c):
    c.poly([(2, 4), (5, 7), (8, 2.5), (11, 7), (14, 4), (13, 12), (3, 12)], "Y")
    c.rect(3, 11, 13, 13, "Y2"); c.px(5, 12, "R"); c.px(8, 12, "C"); c.px(11, 12, "R"); c.px(2, 3, "W"); c.px(8, 2, "W"); c.px(14, 3, "W"); c.px(6, 8, "W")


@icon("npc", "NPC")
def _(c):
    c.disc(8, 8, 6.4, "Y"); c.rect(5, 6, 5, 8, "K"); c.rect(10, 6, 10, 8, "K")
    for x, y in ((4, 10), (5, 11), (6, 11), (7, 12), (8, 12), (9, 11), (10, 11), (11, 10)):
        c.px(x, y, "K")
    c.px(3, 8, "O"); c.px(12, 8, "O"); c.px(5, 3, "W"); c.px(6, 3, "W")


@icon("thoi_gian", "Thời gian")
def _(c):
    c.disc(8, 8, 6.7, "S2"); c.disc(8, 8, 5.6, "W")
    for x, y in ((8, 3), (8, 12), (3, 8), (12, 8)):
        c.px(x, y, "D")
    c.line(8, 8, 8, 4, "K"); c.line(8, 8, 11, 8, "R"); c.px(8, 8, "K")


@icon("ai", "AI")
def _(c):
    c.rect(3, 5, 12, 13, "S"); c.rect(3, 5, 12, 5, "W"); c.rect(1, 8, 2, 10, "S2"); c.rect(13, 8, 14, 10, "S2")
    c.rect(7, 2, 8, 4, "S2"); c.rect(7, 1, 8, 1, "R"); c.rect(5, 7, 6, 9, "C"); c.rect(9, 7, 10, 9, "C")
    c.rect(5, 11, 10, 11, "D"); c.px(6, 12, "D"); c.px(9, 12, "D"); c.px(5, 7, "W"); c.px(9, 7, "W")


@icon("ok", "Thành công")
def _(c):
    c.disc(8, 8, 6.8, "G2")
    c.line(4, 8, 7, 11, "W", 2); c.line(7, 11, 12, 5, "W", 2)


@icon("loi", "Lỗi")
def _(c):
    c.disc(8, 8, 6.8, "R2"); c.line(5, 5, 10, 10, "W", 2); c.line(10, 5, 5, 10, "W", 2)


@icon("canh_gioi", "Cảnh giới")
def _(c):
    for y, col in ((1, "Y"), (5, "O"), (9, "R")):
        c.line(2, y + 4, 8, y - .5, col, 2); c.line(8, y - .5, 13, y + 4, col, 2)


@icon("tai_san", "Tài sản")
def _(c):
    c.rect(2, 10, 9, 13, "Y2"); c.rect(2, 10, 9, 10, "Y"); c.rect(2, 7, 9, 9, "Y"); c.rect(2, 7, 9, 7, "W")
    c.rect(7, 4, 14, 6, "Y"); c.rect(7, 4, 14, 4, "W"); c.rect(7, 7, 14, 9, "Y2"); c.rect(10, 10, 14, 13, "Y2"); c.rect(10, 10, 14, 10, "Y")
    c.px(5, 8, "O"); c.px(11, 5, "O")


@icon("dot_pha", "Đột phá")
def _(c):
    for a in range(8):
        ang = a * math.pi / 4
        c.line(8, 8, 8 + 7 * math.cos(ang), 8 + 7 * math.sin(ang), "Y" if a % 2 == 0 else "O", 1)
    c.disc(8, 8, 3.2, "W"); c.disc(8, 8, 2.2, "Y")


@icon("phap_bao", "Pháp bảo")
def _(c):
    c.disc(8, 7, 5.6, "P"); c.disc(8, 7, 4.4, "P"); c.px(5, 4, "W"); c.px(6, 4, "W"); c.px(5, 5, "W"); c.px(10, 10, "P2"); c.px(9, 10, "P2")
    c.rect(4, 12, 11, 13, "Y2"); c.rect(5, 11, 10, 11, "Y"); c.px(8, 7, "C"); c.px(7, 8, "C")


@icon("the_luc", "Thế lực")
def _(c):
    c.rect(3, 1, 4, 14, "N"); c.poly([(5, 2), (13, 3), (11, 5.5), (13, 8), (5, 8)], "R"); c.poly([(5, 2), (13, 3), (5, 4)], "M")
    c.rect(2, 13, 5, 14, "N2")


@icon("ban_do", "Bản đồ")
def _(c):
    c.rect(2, 3, 13, 12, "T"); c.rect(6, 3, 6, 12, "T2"); c.rect(10, 3, 10, 12, "T2"); c.rect(2, 3, 13, 3, "T2")
    c.line(3, 10, 8, 8, "N", 1); c.line(8, 8, 11, 6, "N", 1)
    c.line(9, 9, 12, 12, "R", 1); c.line(12, 9, 9, 12, "R", 1); c.px(4, 5, "G2"); c.px(5, 5, "G2")


@icon("bien_co", "Biến cố")
def _(c):
    c.poly([(8, 1.5), (15, 14), (1, 14)], "Y"); c.poly([(8, 3.5), (13, 13), (3, 13)], "O"); c.poly([(8, 4), (13.3, 13.2), (2.7, 13.2)], "Y")
    c.rect(7, 6, 8, 10, "K"); c.rect(7, 12, 8, 12, "K")


@icon("dinh_menh", "Định mệnh")
def _(c):
    pts = []
    for i in range(10):
        r = 7 if i % 2 == 0 else 3
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((8 + r * math.cos(a), 8.5 + r * math.sin(a)))
    c.poly(pts, "P"); c.poly([(8, 1.5), (6.8, 6), (9.2, 6)], "M"); c.px(8, 8, "W"); c.px(8, 9, "C")


@icon("truyen_thua", "Truyền thừa")
def _(c):
    c.disc(5, 5, 3.6, "Y"); c.disc(5, 5, 1.4, "V"); c.line(7, 7, 13, 13, "Y2", 2); c.rect(11, 12, 12, 13, "Y2"); c.rect(13, 10, 14, 11, "Y2")
    c.px(3, 3, "W"); c.px(4, 3, "W")


@icon("sao_luu", "Sao lưu")
def _(c):
    c.rect(2, 2, 13, 13, "B2"); c.rect(4, 2, 11, 5, "S"); c.rect(9, 3, 10, 4, "D"); c.rect(4, 8, 11, 13, "W")
    c.rect(5, 10, 10, 10, "S2"); c.rect(5, 12, 10, 12, "S2")


@icon("thong_ke", "Thống kê")
def _(c):
    c.rect(2, 9, 4, 13, "G"); c.rect(6, 5, 8, 13, "B"); c.rect(10, 2, 12, 13, "O"); c.rect(1, 14, 14, 14, "S2")
    c.px(2, 9, "W"); c.px(6, 5, "W"); c.px(10, 2, "W")


# ── các thế giới ─────────────────────────────────────────────────────────────
@icon("w_mortal", "Phàm Nhân Giới")
def _(c):
    c.rect(11, 2, 12, 6, "R2"); c.poly([(0.5, 8), (8, 1.8), (15.5, 8)], "R"); c.rect(3, 8, 12, 13, "T"); c.rect(3, 8, 12, 8, "T2")
    c.rect(7, 10, 8, 13, "N2"); c.rect(4, 9, 5, 10, "C"); c.rect(10, 9, 11, 10, "C"); c.px(4, 9, "W")


@icon("w_wuxia", "Võ Hiệp Giới")
def _(c):
    c.line(13, 2, 5, 10, "S", 2); c.line(14, 1, 13, 2, "W", 1); c.line(3, 8, 7, 12, "Y", 2); c.line(4, 11, 2, 13, "N", 2); c.px(1, 14, "Y"); c.px(12, 3, "W"); c.px(11, 4, "W")


@icon("w_cultivation", "Tu Tiên Giới")
def _(c):
    c.disc(12, 3.5, 1.8, "Y"); c.poly([(0, 14), (5, 5), (8, 10), (11, 6), (16, 14)], "G2"); c.poly([(5, 5), (3.8, 7.5), (5, 6.8), (6.3, 7.8)], "W")
    c.rect(1, 11, 7, 12, "W"); c.rect(3, 10, 5, 10, "W"); c.rect(9, 12, 14, 13, "W"); c.rect(11, 11, 13, 11, "W")


@icon("w_magic", "Ma Pháp Giới")
def _(c):
    c.line(2, 13, 9, 6, "N", 2); c.poly([(11.5, 0.8), (12.8, 3.4), (15.5, 4.2), (12.8, 5), (11.5, 7.8), (10.2, 5), (7.5, 4.2), (10.2, 3.4)], "Y")
    c.px(4, 4, "C"); c.px(3, 8, "M"); c.px(14, 10, "C"); c.px(12, 12, "P")


@icon("w_fantasy", "Kỳ Huyễn Giới")
def _(c):
    c.poly([(1.5, 2), (14.5, 2), (14.5, 8.5), (8, 15), (1.5, 8.5)], "B2"); c.poly([(3, 3.5), (13, 3.5), (13, 8), (8, 13), (3, 8)], "B")
    c.rect(7, 4, 8, 11, "Y"); c.rect(5, 6, 10, 7, "Y"); c.px(4, 4, "W"); c.px(5, 4, "W")


@icon("w_apocalypse", "Tận Thế Giới")
def _(c):
    c.disc(8, 8, 7, "Y")
    for y in range(N):
        for x in range(N):
            dx, dy = x + .5 - 8, y + .5 - 8
            r = math.hypot(dx, dy)
            a = (math.degrees(math.atan2(dy, dx)) + 90) % 120
            if 2.2 < r < 6.3 and a < 60:
                c.px(x, y, "K")
            if r < 1.7:
                c.px(x, y, "K")


@icon("w_primordial", "Hồng Hoang Giới")
def _(c):
    c.line(3, 14, 11, 3, "N", 2); c.poly([(8.5, 1.2), (14.8, 2.6), (14.8, 9.3), (9.5, 10.3), (11.5, 5.8)], "S"); c.poly([(9.5, 1.8), (14, 3), (14, 5), (10.8, 4.2)], "W")
    c.rect(2, 13, 4, 14, "N2")


@icon("w_mythology", "Thần Thoại Giới")
def _(c):
    c.poly([(0.5, 6.3), (8, 1.2), (15.5, 6.3)], "S"); c.poly([(3, 5.8), (8, 2.8), (13, 5.8)], "W")
    for x in (2, 5, 8, 11):
        c.rect(x + 1, 7, x + 2, 12, "W"); c.px(x + 2, 8, "S"); c.px(x + 2, 10, "S")
    c.rect(1, 13, 14, 14, "S2"); c.rect(1, 12, 14, 12, "S"); c.px(8, 4, "Y")


@icon("w_multiverse", "Đa Nguyên Giới")
def _(c):
    cols = ["R", "O", "Y", "G", "C", "B", "P", "M"]
    for y in range(N):
        for x in range(N):
            dx, dy = x + .5 - 8, y + .5 - 8
            r = math.hypot(dx, dy)
            if 2.6 <= r <= 7:
                a = math.atan2(dy, dx) + r * 0.55
                c.px(x, y, cols[int((a / (2 * math.pi)) % 1 * len(cols))])
            elif r < 2.6:
                c.px(x, y, "V")
    c.px(8, 8, "W")


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    sheet = []
    for name, fn in ICONS.items():
        c = Canvas()
        fn(c)
        c.outline("K")
        rows = [[p or (0, 0, 0, 0) for p in row] for row in c.p]
        (OUT / f"tm_{name}.png").write_bytes(png(rows, SCALE))
        manifest.append({"name": f"tm_{name}", "key": name, "label": LABELS[name], "file": f"tm_{name}.png"})
        sheet.append((name, rows))
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    try:  # preview có nhãn (tuỳ chọn)
        from PIL import Image, ImageDraw
        cols, cell = 8, 112
        h = -(-len(sheet) // cols) * cell
        img = Image.new("RGB", (cols * cell, h), (43, 45, 49))
        d = ImageDraw.Draw(img)
        for i, (name, rows) in enumerate(sheet):
            im = Image.open(OUT / f"tm_{name}.png").resize((64, 64), Image.NEAREST)
            x, y = (i % cols) * cell + 24, (i // cols) * cell + 10
            img.paste(im, (x, y), im)
            d.text(((i % cols) * cell + 6, y + 72), name[:17], fill=(200, 200, 210))
        img.save(OUT / "preview.png")
    except ImportError:
        pass
    print(f"Đã tạo {len(ICONS)} emoji tại {OUT}")


if __name__ == "__main__":
    build()
