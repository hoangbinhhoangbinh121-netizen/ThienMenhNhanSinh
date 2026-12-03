"""Cắt bảng emoji nguồn (assets/source/emoji_sheet.png) thành từng file PNG 128×128 nền trong suốt.
Thứ tự ô (trái→phải, trên→dưới) khớp danh sách KEYS bên dưới.  Cần Pillow, numpy, scipy (chỉ dùng khi cắt lại, không cần khi chạy bot).
Chạy:  python scripts/slice_emoji_sheet.py [đường_dẫn_bảng.png]"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.ndimage as ndi
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "emojis"
SIZE, PAD = 128, 6
KEYS = [
    ("linh_thach", "Linh Thạch"), ("tang_kinh_cac", "Tàng Kinh Các"), ("than_thong", "Thần Thông"), ("van_bao_cac", "Vạn Bảo Các"),
    ("the_chat", "Thể Chất"), ("di_san", "Di Sản"), ("luan_hoi", "Luân Hồi"), ("ngoai_gioi", "Ngoại Giới"),
    ("nhan_sinh", "Nhân Sinh"), ("the_gioi", "Thế Giới"), ("admin", "Quản trị"), ("thanh_tuu", "Thành tựu"),
    ("danh_hieu", "Danh hiệu"), ("npc", "NPC"), ("thoi_gian", "Thời gian"), ("ai", "AI"),
    ("ok", "Thành công"), ("loi", "Lỗi"), ("canh_gioi", "Cảnh giới"), ("tai_san", "Tài sản"),
    ("dot_pha", "Đột phá"), ("phap_bao", "Pháp bảo"), ("the_luc", "Thế lực"), ("ban_do", "Bản đồ"),
    ("bien_co", "Biến cố"), ("dinh_menh", "Định mệnh"), ("truyen_thua", "Truyền thừa"), ("sao_luu", "Sao lưu"),
    ("thong_ke", "Thống kê"), ("w_mortal", "Phàm Nhân Giới"), ("w_wuxia", "Võ Hiệp Giới"), ("w_cultivation", "Tu Tiên Giới"),
    ("w_magic", "Ma Pháp Giới"), ("w_fantasy", "Kỳ Huyễn Giới"), ("w_apocalypse", "Tận Thế Giới"),
    ("w_primordial", "Hồng Hoang Giới"), ("w_mythology", "Thần Thoại Giới"), ("w_multiverse", "Đa Nguyên Giới"),
]


def main(src: Path) -> None:
    im = Image.open(src).convert("RGB")
    a = np.array(im).astype(int)
    bg = np.median(a[:8].reshape(-1, 3), axis=0)
    diff = np.abs(a - bg).sum(axis=2)
    # 1) các dải ngang có nội dung: xen kẽ [icon][nhãn chữ] → chỉ lấy dải cao (icon)
    rows, bands, start = (diff > 40).sum(axis=1), [], None
    for y, v in enumerate(list(rows) + [0]):
        if v and start is None:
            start = y
        elif not v and start is not None:
            bands.append((start, y - 1)); start = None
    icon_bands = [b for b in bands if b[1] - b[0] > 60]
    boxes = []
    for y0, y1 in icon_bands:
        lab, n = ndi.label(ndi.binary_dilation(diff[y0:y1 + 1] > 40, iterations=6))
        row = []
        for sl in ndi.find_objects(lab):
            h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
            if h > 40 and w > 40:
                row.append((sl[1].start, y0 + sl[0].start, sl[1].stop, y0 + sl[0].stop))
        boxes += sorted(row)
    assert len(boxes) == len(KEYS), f"tìm thấy {len(boxes)} icon, cần {len(KEYS)}"
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for (key, label), (x0, y0, x1, y1) in zip(KEYS, boxes):
        m = 8
        crop = a[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m]
        d = np.abs(crop - bg).sum(axis=2)
        # nền = vùng gần màu nền và nối với mép ảnh cắt → trong suốt (giữ nguyên viền tối bên trong icon)
        bgmask = d <= 14
        lab, _ = ndi.label(bgmask)
        edge = set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])
        edge.discard(0)
        outside = np.isin(lab, list(edge))
        alpha = np.where(outside, 0, 255).astype(np.uint8)
        alpha = ndi.binary_opening(alpha > 0, iterations=1).astype(np.uint8) * 255
        cl, cn = ndi.label(alpha > 0)  # bỏ vết nhiễu li ti (không đụng các hạt lấp lánh lớn hơn)
        sizes = ndi.sum(alpha > 0, cl, range(1, cn + 1))
        for i, sz in enumerate(sizes, 1):
            if sz < 30:
                alpha[cl == i] = 0
        rgba = np.dstack([crop.astype(np.uint8), alpha])
        ys, xs = np.where(alpha > 0)
        rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        icon = Image.fromarray(rgba, "RGBA")
        scale = (SIZE - 2 * PAD) / max(icon.size)
        icon = icon.resize((max(1, round(icon.width * scale)), max(1, round(icon.height * scale))), Image.LANCZOS)
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        canvas.paste(icon, ((SIZE - icon.width) // 2, (SIZE - icon.height) // 2), icon)
        canvas.save(OUT / f"tm_{key}.png", optimize=True)
        manifest.append({"name": f"tm_{key}", "key": key, "label": label, "file": f"tm_{key}.png"})
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # preview trên nền tối + nền sáng để kiểm tra độ trong suốt
    cols, cell = 8, 112
    h = -(-len(KEYS) // cols) * cell
    prev = Image.new("RGB", (cols * cell, h * 2), (43, 45, 49))
    prev.paste(Image.new("RGB", (cols * cell, h), (245, 245, 247)), (0, h))
    for i, m in enumerate(manifest):
        e = Image.open(OUT / m["file"]).resize((88, 88), Image.LANCZOS)
        for off in (0, h):
            prev.paste(e, ((i % cols) * cell + 12, (i // cols) * cell + 10 + off), e)
    prev.save(OUT / "preview.png")
    print(f"Đã cắt {len(manifest)} emoji → {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "source" / "emoji_sheet.png")
