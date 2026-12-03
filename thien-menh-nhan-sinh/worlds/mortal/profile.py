from worlds.shared.base_profile import (LifespanRule, WorldProfile, make_categories, make_currencies, make_identities,
                                        make_items, make_professions, make_races, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

PROFILE = WorldProfile(
    world_id=1, key="mortal", version=1, name="Phàm Nhân Giới", han_name="凡人界",
    tagline="Xã hội cổ đại: triều đình, gia tộc, thương nhân, sinh lão bệnh tử.",
    tier=1, sim_cost=100, power_family="mundane", power_system=None,
    currencies=make_currencies([("Đồng tiền", 1), ("Bạc lượng", 1_000), ("Hoàng kim", 10_000)])
    + make_currencies([("Ngân phiếu", 100_000)], kind="paper"),
    item_grades=("Thô sơ", "Thường", "Tốt", "Quý", "Trân bảo"),
    item_categories=make_categories("Lương thực|Quần áo|Thuốc|Sách|Vũ khí|Nhà cửa|Đất đai|Khế ước|Tài sản gia tộc"),
    items=make_items("mortal", [("Gạo tẻ", "Lương thực", 0, 5), ("Áo vải thô", "Quần áo", 0, 30), ("Thuốc cảm", "Thuốc", 1, 200),
                                ("Tứ thư ngũ kinh", "Sách", 2, 3000), ("Đao sắt", "Vũ khí", 1, 2000), ("Ruộng một mẫu", "Đất đai", 2, 20000)]),
    professions=make_professions("Nông dân|Thợ thủ công|Thương nhân|Quan lại|Binh sĩ|Thầy thuốc|Thư sinh|Võ sư"),
    races=make_races([("Con người", 1.0)]),
    identities=make_identities([("Con cháu thế gia", 10, 4), ("Người bình thường", 38, 2), ("Trẻ mồ côi", 10, 0),
                                ("Thiếu chủ sa sút", 8, 2), ("Hoàng tộc", 3, 5), ("Thương nhân", 12, 3), ("Quý tộc", 6, 4)]),
    eras=("Thời loạn lạc", "Thời thịnh trị", "Thời suy vong", "Thời cải cách"),
    faction_tiers=make_tiers("Gia tộc|Làng xã|Thương hội|Quân đội|Triều đình|Quốc gia"),
    regions=("Kinh thành", "Thôn quê", "Trấn thương mại", "Biên ải", "Vùng sông nước"),
    tech_grades=("Thô sơ", "Thành thạo", "Tinh thông"),
    rules={"max_turn_years": 2, "income_cap_base": 20_000, "supernatural": False, "death_permanent": True},
    lifespan=LifespanRule(60, 100, "Sinh lão bệnh tử, không có phép kéo dài tuổi thọ."),
    combat_system="Võ học sơ cấp, giao tranh quân đội", survival_system="Đói rét, dịch bệnh, loạn lạc, thuế khoá",
    death_conditions=DEATHS, ending_types=ENDINGS, loadout_cap=1,
    max_import_grade_ratio=0.2,
    extra={"systems": ["Học tập", "Khoa cử", "Thương nghiệp", "Quan trường", "Gia đình", "Quân sự", "Võ học", "Chính trị"]},
)
