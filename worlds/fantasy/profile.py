from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldProfile, make_categories, make_currencies,
                                        make_identities, make_items, make_professions, make_races, make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([("Chiến Sĩ", 70), ("Kỵ Sĩ", 80), ("Đại Kỵ Sĩ", 100), ("Anh Hùng", 150), ("Truyền Thuyết", 300),
                      ("Thánh Vực", 600), ("Bán Thần", 1_500), ("Thần Linh", 10_000)], minor=5)

PROFILE = WorldProfile(
    world_id=5, key="fantasy", version=1, name="Kỳ Huyễn Giới", han_name="奇幻世界",
    tagline="Kỵ sĩ, rồng, thánh vật và những anh hùng truyền thuyết.",
    tier=5, sim_cost=800, power_family="aura",
    power_system=PowerSystem("ky_huyen", "Đấu khí & Anh hùng", REALMS, ("Đấu khí",), "Con đường chiến sĩ đến thần linh."),
    currencies=make_currencies([("Đồng", 1), ("Bạc", 100), ("Vàng", 10_000), ("Ma tinh", 1_000_000)]),
    item_grades=("Thường", "Tinh xảo", "Hiếm", "Sử thi", "Truyền thuyết", "Thần thoại"),
    item_categories=make_categories("Vũ khí|Giáp|Khiên|Ma thạch|Thánh vật|Thần khí|Dược phẩm|Long tinh|Ma thú hạch|Cổ vật"),
    items=make_items("fantasy", [("Kiếm sắt", "Vũ khí", 0, 300), ("Giáp da", "Giáp", 0, 400), ("Thuốc hồi máu", "Dược phẩm", 1, 500),
                                 ("Khiên thép", "Khiên", 1, 1200), ("Ma thú hạch sơ cấp", "Ma thú hạch", 1, 3000)]),
    professions=make_professions("Kiếm Sĩ|Cung Thủ|Thuẫn Vệ|Thích Khách|Mục Sư|Thuật Sĩ|Triệu Hoán Sư|Luyện Kim Sư"),
    races=make_races([("Nhân loại", 1.0), ("Tinh linh", 2.5), ("Người lùn", 1.6), ("Thú nhân", 0.9)]),
    identities=make_identities([("Con cháu quý tộc", 10, 4), ("Dân thường", 32, 1), ("Trẻ mồ côi", 12, 0), ("Học trò kỵ sĩ", 14, 2),
                                ("Nhà thám hiểm", 14, 2), ("Người mang huyết mạch rồng", 4, 3), ("Thương nhân", 10, 3)]),
    eras=("Thời đại anh hùng", "Chiến tranh ma vương", "Thời kỳ vương quốc phân tranh", "Kỷ nguyên long tộc"),
    faction_tiers=make_tiers("Đội mạo hiểm|Hội thợ săn|Kỵ sĩ đoàn|Giáo hội|Vương quốc|Đế quốc|Thần điện"),
    regions=("Thủ đô vương quốc", "Làng biên giới", "Mê cung cổ", "Rừng cổ thụ", "Núi rồng"),
    tech_grades=("Thường", "Hiếm", "Anh hùng", "Truyền thuyết", "Thần thoại"),
    special_stats={"dau_khi": "Đấu khí", "ma_khang": "Ma kháng", "the_luc": "Thể lực"},
    rules={"max_turn_years": 5, "income_cap_base": 10_000, "supernatural": True, "death_permanent": True},
    lifespan=LifespanRule(75, 115, "Đấu khí và chủng tộc quyết định tuổi thọ."),
    combat_system="Đấu khí, kỹ năng nghề nghiệp, đội hình", survival_system="Ma thú, chiến tranh, lời nguyền",
    death_conditions=DEATHS + ("Lời nguyền",), ending_types=ENDINGS, loadout_cap=2, max_import_grade_ratio=0.5,
)
