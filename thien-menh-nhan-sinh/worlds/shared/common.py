from __future__ import annotations

ENDINGS = ("Thọ chung", "Bệnh tật", "Tai nạn", "Chiến tranh", "Thất bại", "Tử vong do biến cố", "Thành tựu đặc biệt")
DEATHS = ("Hết tuổi thọ", "Bệnh nặng", "Tai nạn", "Chết trong chiến tranh", "Bị sát hại", "Thiên tai")
ENDING_RETENTION = {  # tỉ lệ tối đa tài sản còn thu hồi được theo kiểu kết cục
    "Thọ chung": 1.0, "Bệnh tật": 0.9, "Tai nạn": 0.8, "Chiến tranh": 0.6, "Thất bại": 0.5,
    "Tử vong do biến cố": 0.6, "Thành tựu đặc biệt": 1.0, "Thành tiên": 1.0, "Trường sinh": 1.0,
}
