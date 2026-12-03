from __future__ import annotations

import random

HAN_FAMILY = ["Lý", "Trần", "Lâm", "Vương", "Dương", "Tiêu", "Diệp", "Mộ Dung", "Tô", "Hàn", "Liễu", "Cố", "Thẩm", "Bạch", "Triệu", "Trương", "Chu", "Lục", "Phong", "Cung"]
HAN_M = ["Phàm", "Thiên", "Vân", "Hạo", "Minh", "Nguyên", "Kiệt", "Phong", "Dật", "Trì", "Uyên", "Thần", "Tuấn", "Lăng", "Hiên", "Tiêu", "Dực", "Thanh"]
HAN_F = ["Nguyệt", "Tuyết", "Linh", "Dao", "Yên", "Thanh", "Lam", "Y", "Nhược", "Tố", "Hoa", "Mộng", "Ngọc", "Khanh", "Vi", "Sương"]
WEST_M = ["Aldric", "Kael", "Thorin", "Edric", "Lucan", "Darius", "Orin", "Rowan", "Cedric", "Alaric", "Gareth", "Ronan"]
WEST_F = ["Elara", "Lyra", "Seraphine", "Mira", "Isolde", "Freya", "Nyx", "Aria", "Selene", "Elowen", "Brienne", "Thalia"]
WEST_FAM = ["Stormwind", "Ashford", "Blackwood", "Silverhand", "Dawnbringer", "Ironfist", "Nightshade", "Evergreen", "Highmoor", "Ravenhill"]
VN_FAM = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi", "Đỗ", "Ngô", "Phan", "Dương"]
VN_MID_M, VN_MID_F = ["Văn", "Minh", "Quốc", "Hữu", "Đức"], ["Thị", "Ngọc", "Thanh", "Mai", "Phương"]
VN_M = ["An", "Bình", "Cường", "Dũng", "Hải", "Hùng", "Nam", "Phúc", "Quân", "Tuấn", "Khoa", "Long"]
VN_F = ["Hà", "Lan", "Linh", "Thảo", "Trang", "Vy", "Mai", "Nhi", "Phương", "Hạnh", "Ngân", "Châu"]

STYLES = {"mortal": "han", "wuxia": "han", "cultivation": "han", "primordial": "han", "magic": "west", "fantasy": "west",
          "mythology": "west", "apocalypse": "vn", "multiverse": "vn"}
PLACE_SUFFIX = ["Sơn", "Hà", "Phong", "Cốc", "Lâm", "Hải", "Thành", "Đài", "Các", "Điện"]


def make_name(rng: random.Random, world_key: str, gender: str = "nam") -> str:
    style = STYLES.get(world_key, "han")
    m = gender == "nam"
    if style == "han":
        return f"{rng.choice(HAN_FAMILY)} {rng.choice(HAN_M if m else HAN_F)}"
    if style == "west":
        return f"{rng.choice(WEST_M if m else WEST_F)} {rng.choice(WEST_FAM)}"
    return f"{rng.choice(VN_FAM)} {rng.choice(VN_MID_M if m else VN_MID_F)} {rng.choice(VN_M if m else VN_F)}"


def make_faction_name(rng: random.Random, world_key: str, tier_name: str) -> str:
    style = STYLES.get(world_key, "han")
    if style == "west":
        return f"{tier_name} {rng.choice(WEST_FAM)}"
    if style == "vn":
        return f"{tier_name} {rng.choice(['Bình Minh', 'Hy Vọng', 'Thép Xanh', 'Tân Thế', 'Ánh Dương', 'Thành Đồng'])}"
    return f"{tier_name} {rng.choice(HAN_M)} {rng.choice(PLACE_SUFFIX)}"
