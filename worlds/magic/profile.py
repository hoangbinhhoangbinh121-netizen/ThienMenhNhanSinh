import random

from worlds.magic.elements import roll_affinity
from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldAdapter, WorldProfile, make_categories,
                                        make_currencies, make_identities, make_items, make_professions, make_races,
                                        make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([("Học Đồ", 80), ("Ma Pháp Sư", 100), ("Đại Ma Pháp Sư", 150), ("Ma Đạo Sư", 250),
                      ("Đại Ma Đạo Sư", 400), ("Pháp Thánh", 800), ("Pháp Thần", 2_000)], minor=5)

PROFILE = WorldProfile(
    world_id=4, key="magic", version=1, name="Ma Pháp Giới", han_name="魔法世界",
    tagline="Học viện, tháp ma pháp và mười nguyên tố.",
    tier=4, sim_cost=700, power_family="mana",
    power_system=PowerSystem("ma_phap", "Ma pháp", REALMS, ("Ma lực", "Ma tinh"), "Phát triển qua nguyên tố và ma lực."),
    currencies=make_currencies([("Đồng bạc", 1), ("Đồng vàng", 100), ("Ma tinh", 10_000), ("Tinh thạch ma lực", 1_000_000)]),
    item_grades=("Sơ giai", "Trung giai", "Cao giai", "Cấm giai", "Thần giai"),
    item_categories=make_categories("Ma trượng|Pháp trượng|Ma pháp thư|Ma pháp trận|Ma tinh|Ma dược|Ma thú hạch|Ma pháp trang bị|Pháp bào|Ma pháp quyển trục|Khế ước ma thú"),
    items=make_items("magic", [("Ma trượng gỗ sồi", "Ma trượng", 0, 400), ("Ma dược hồi phục", "Ma dược", 1, 600), ("Quyển trục Hỏa Cầu", "Ma pháp quyển trục", 1, 1500),
                               ("Pháp bào học đồ", "Pháp bào", 0, 800), ("Ma thú hạch nhị giai", "Ma thú hạch", 2, 9000)]),
    professions=make_professions("Ma Pháp Sư|Luyện Kim Thuật Sư|Ma Dược Sư|Triệu Hoán Sư|Ma Pháp Trận Sư|Ma Đạo Công Tượng Sư"),
    races=make_races([("Nhân loại", 1.0), ("Tinh linh", 3.0), ("Người lùn", 1.6)]),
    identities=make_identities([("Quý tộc pháp sư", 10, 4), ("Người bình thường", 30, 1), ("Trẻ mồ côi", 10, 0), ("Học đồ học viện", 22, 2),
                                ("Con thương nhân", 12, 3), ("Người mang huyết mạch đặc biệt", 6, 3), ("Nhà thám hiểm", 10, 2)]),
    eras=("Thời đại hoàng kim ma pháp", "Chiến tranh nguyên tố", "Thời kỳ suy tàn ma lực", "Kỷ nguyên học viện"),
    faction_tiers=make_tiers("Thầy trò|Học viện|Ma pháp tháp|Hội ma pháp|Vương quốc|Đế quốc|Hội Pháp Thánh"),
    regions=("Học viện ma pháp", "Thành bang thương mại", "Rừng tinh linh", "Hầm mỏ ma tinh", "Tháp ma pháp cổ"),
    tech_grades=("Sơ giai", "Trung giai", "Cao giai", "Cấm chú", "Thần chú"),
    special_stats={"ma_luc": "Ma lực", "tinh_than_luc": "Tinh thần lực", "nguyen_to_tuong_thich": "Nguyên tố tương thích", "ma_phap_cam_ung": "Ma pháp cảm ứng"},
    resources=("Ma lực",),
    rules={"immutable_stats": ["nguyen_to_tuong_thich"], "max_turn_years": 5, "income_cap_base": 10_000, "supernatural": True, "death_permanent": True},
    lifespan=LifespanRule(85, 120, "Ma lực kéo dài tuổi thọ theo cấp bậc."),
    combat_system="Niệm chú, ma pháp trận, nguyên tố khắc chế", survival_system="Ma lực cạn kiệt, phản phệ, ma thú",
    death_conditions=DEATHS + ("Ma lực phản phệ",), ending_types=ENDINGS, loadout_cap=2, max_import_grade_ratio=0.5,
)


class Adapter(WorldAdapter):
    def roll_special(self, rng: random.Random):
        aff = roll_affinity(rng)
        stats = {"ma_luc": max(5, int(rng.gauss(45, 14))), "tinh_than_luc": max(5, int(rng.gauss(45, 14))),
                 "nguyen_to_tuong_thich": aff["strength"], "ma_phap_cam_ung": max(5, int(rng.gauss(45, 15)))}
        return stats, [aff]
