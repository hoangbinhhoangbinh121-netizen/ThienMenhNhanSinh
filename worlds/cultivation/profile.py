import random

from worlds.cultivation.spiritual_roots import roll_root
from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldAdapter, WorldProfile, make_categories,
                                        make_currencies, make_identities, make_items, make_professions, make_races,
                                        make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([
    ("Luyện Khí", 120), ("Trúc Cơ", 200), ("Kim Đan", 500), ("Nguyên Anh", 1_000), ("Hóa Thần", 2_000),
    ("Luyện Hư", 4_000), ("Hợp Thể", 8_000), ("Đại Thừa", 15_000), ("Độ Kiếp", 20_000), ("Chân Tiên", 50_000),
    ("Kim Tiên", 100_000), ("Thái Ất Kim Tiên", 300_000), ("Đại La Kim Tiên", 1_000_000), ("Tiên Quân", 5_000_000),
    ("Tiên Tôn", 20_000_000), ("Tiên Đế", 100_000_000)])

PROFILE = WorldProfile(
    world_id=3, key="cultivation", version=1, name="Tu Tiên Giới", han_name="修仙界",
    tagline="Nghịch thiên tu hành, từ Luyện Khí đến Tiên Đế.",
    tier=3, sim_cost=500, power_family="qi",
    power_system=PowerSystem("tu_tien", "Tu tiên", REALMS, ("Linh khí", "Linh thạch (trong giới)"), "Mỗi đại cảnh giới có tiểu cảnh giới theo cấu hình."),
    # Lưu ý: Linh Thạch trong thế giới này là tiền tệ nội bộ, TÁCH BIỆT với Linh Thạch Ngoại Giới.
    currencies=make_currencies([("Hạ phẩm Linh Thạch", 1), ("Trung phẩm Linh Thạch", 100), ("Thượng phẩm Linh Thạch", 10_000), ("Cực phẩm Linh Thạch", 1_000_000)]),
    item_grades=("Phàm khí", "Pháp khí", "Linh khí", "Pháp bảo", "Linh bảo", "Tiên khí", "Thần khí"),
    item_categories=make_categories("Linh dược|Đan dược|Linh thảo|Linh tài|Pháp khí|Linh khí|Pháp bảo|Linh bảo|Tiên khí|Thần khí|Tiên tài|Trận bàn|Phù lục|Công pháp|Bí thuật|Linh thú|Tiên thú"),
    items=make_items("cultivation", [("Tụ Khí Đan", "Đan dược", 1, 100), ("Huyết Tham", "Linh thảo", 1, 300), ("Phi kiếm hạ phẩm", "Pháp khí", 1, 800),
                                     ("Hỏa Cầu Phù", "Phù lục", 1, 50), ("Trúc Cơ Đan", "Đan dược", 2, 20_000), ("Linh Thú Trứng", "Linh thú", 2, 5_000)]),
    professions=make_professions("Luyện Đan Sư|Luyện Khí Sư|Trận Pháp Sư|Phù Sư|Ngự Thú Sư|Linh Thực Sư|Khôi Lỗi Sư|Giám Bảo Sư"),
    races=make_races([("Nhân tộc", 1.0), ("Yêu tộc", 1.4), ("Hải tộc", 1.2)]),
    identities=make_identities([("Con cháu thế gia tu tiên", 12, 4), ("Người bình thường", 30, 1), ("Trẻ mồ côi", 12, 0), ("Thiếu chủ sa sút", 8, 2),
                                ("Đệ tử tông môn", 18, 2), ("Người mang huyết mạch đặc biệt", 5, 3), ("Tán tu", 15, 1)]),
    eras=("Linh khí phục hồi", "Mạt pháp thời đại", "Thịnh thế tông môn", "Thượng cổ di tích hiện thế"),
    faction_tiers=make_tiers("Tán Tu|Gia Tộc Tu Tiên|Tiểu Tông Môn|Đại Tông Môn|Thánh Địa|Tiên Cung|Tiên Triều"),
    regions=("Phường thị tán tu", "Sơn môn", "Thành phàm nhân", "Bí cảnh ngoại vi", "Hoang vu cổ địa"),
    tech_grades=("Phàm", "Hoàng", "Huyền", "Địa", "Thiên", "Thánh", "Tiên", "Thần", "Đế"),
    special_stats={"linh_can": "Linh căn", "linh_luc": "Linh lực", "than_thuc": "Thần thức", "can_cot": "Căn cốt"},
    resources=("Linh khí",),
    rules={"immutable_stats": ["linh_can"], "max_turn_years": 20, "income_cap_base": 8_000, "supernatural": True, "death_permanent": True, "tribulation": True},
    lifespan=LifespanRule(80, 130, "Tuổi thọ tăng theo đại cảnh giới."),
    combat_system="Pháp thuật, pháp bảo, trận pháp, thần thức", survival_system="Tài nguyên tu luyện, tâm ma, thiên kiếp",
    death_conditions=DEATHS + ("Tâm ma", "Thiên kiếp", "Bị đoạt xá"), ending_types=ENDINGS + ("Thành tiên", "Trường sinh"),
    loadout_cap=3, max_import_grade_ratio=1.0,
)


class Adapter(WorldAdapter):
    def roll_special(self, rng: random.Random):
        root = roll_root(rng)
        stats = {"linh_can": root["stat"], "linh_luc": max(5, int(rng.gauss(40, 12))),
                 "than_thuc": max(5, int(rng.gauss(40, 12))), "can_cot": max(5, int(rng.gauss(45, 14)))}
        return stats, [root]

    def format_realm(self, rank, stage=1):
        r = self.profile.power_system.realm_by_rank(rank)
        if rank <= 8:
            names = ["Sơ kỳ", "Trung kỳ", "Hậu kỳ", "Đại viên mãn"]
            return f"{r.name} {names[min((stage - 1) // 3, 3)]}"
        return r.name
