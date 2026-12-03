from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldProfile, make_categories, make_currencies,
                                        make_identities, make_items, make_professions, make_races, make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([("Phàm Linh", 100), ("Luyện Tinh Hóa Khí", 300), ("Luyện Khí Hóa Thần", 800), ("Luyện Thần Phản Hư", 2_000),
                      ("Phản Hư Hợp Đạo", 5_000), ("Tiên Đạo", 10_000), ("Kim Tiên", 30_000), ("Thái Ất", 100_000),
                      ("Đại La", 1_000_000), ("Chuẩn Thánh", 10_000_000), ("Thánh Nhân", 1_000_000_000)])

PROFILE = WorldProfile(
    world_id=7, key="primordial", version=1, name="Hồng Hoang Giới", han_name="洪荒世界",
    tagline="Thời khai thiên lập địa: linh bảo, công đức, khí vận, đạo quả.",
    tier=7, sim_cost=1500, power_family="dao",
    power_system=PowerSystem("hong_hoang", "Đạo Hồng Hoang", REALMS, ("Linh khí", "Tiên thiên nguyên khí", "Công đức", "Khí vận", "Bản nguyên")),
    currencies=make_currencies([("Linh tinh", 1), ("Nguyên tinh", 10_000)]),
    item_grades=("Hậu thiên", "Tiên thiên", "Chí bảo", "Hỗn nguyên chí bảo"),
    item_categories=make_categories("Tiên Thiên Linh Bảo|Hậu Thiên Linh Bảo|Tiên Thiên Chí Bảo|Thần vật|Linh căn|Tiên thiên linh căn|Công đức|Khí vận|Đạo quả|Thiên địa kỳ vật"),
    items=make_items("primordial", [("Hậu thiên linh bảo sơ phẩm", "Hậu Thiên Linh Bảo", 0, 2_000), ("Thiên địa kỳ vật", "Thiên địa kỳ vật", 1, 50_000),
                                    ("Tiên thiên linh căn mầm", "Tiên thiên linh căn", 2, 800_000)]),
    professions=make_professions("Tu sĩ|Luyện bảo sư|Ngộ đạo giả|Yêu soái|Vu sĩ|Tế tự|Đạo đồng"),
    races=make_races([("Nhân tộc", 1.0), ("Yêu tộc", 6.0), ("Vu tộc", 4.0), ("Long tộc", 10.0)]),
    identities=make_identities([("Sinh linh sơ khai", 40, 0), ("Đệ tử đạo thống", 18, 2), ("Huyết mạch thượng cổ", 8, 3),
                                ("Bộ lạc nhân tộc", 24, 1), ("Con cháu yêu tộc", 10, 3)]),
    eras=("Hỗn độn sơ khai", "Long Hán sơ kiếp", "Vu Yêu đại chiến", "Phong thần nhân kiếp"),
    faction_tiers=make_tiers("Bộ lạc|Yêu tộc|Vu tộc|Tiên giáo|Đại giáo|Thiên đình|Thánh nhân đạo thống"),
    regions=("Bất Chu sơn", "Đông Hải", "Côn Lôn", "Thập vạn đại sơn", "Hỗn độn ngoại vực"),
    tech_grades=("Hậu thiên", "Tiên thiên", "Đại La", "Hỗn nguyên", "Đại đạo"),
    special_stats={"linh_can": "Linh căn", "cong_duc": "Công đức", "ban_nguyen": "Bản nguyên"},
    resources=("Linh khí", "Tiên thiên nguyên khí", "Công đức", "Khí vận", "Bản nguyên"),
    rules={"immutable_stats": ["linh_can"], "max_turn_years": 100, "income_cap_base": 5_000, "supernatural": True, "death_permanent": True, "karma": True},
    lifespan=LifespanRule(120, 150, "Tuổi thọ theo đạo hạnh, có thể đến vô lượng."),
    combat_system="Thần thông, linh bảo, đại đạo pháp tắc", survival_system="Kiếp nạn, nhân quả, tranh đoạt khí vận",
    death_conditions=DEATHS + ("Lượng kiếp", "Thiên đạo phản phệ"), ending_types=ENDINGS + ("Thành tiên", "Trường sinh"),
    loadout_cap=3, max_import_grade_ratio=0.8,
)
