from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldProfile, make_categories, make_currencies,
                                        make_identities, make_items, make_professions, make_races, make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

# Ghi chú triển khai: thêm bậc 0 "Phàm Thể" (người chưa thức tỉnh thần tính) để mọi nhân vật có điểm xuất phát.
REALMS = make_realms([("Phàm Thể", 70), ("Thần tính", 150), ("Thần huyết", 400), ("Thần cách", 1_500), ("Thần quyền", 6_000),
                      ("Thần vực", 30_000), ("Thần quốc", 200_000), ("Thần linh", 2_000_000), ("Chủ Thần", 1_000_000_000)], minor=3)

PROFILE = WorldProfile(
    world_id=8, key="mythology", version=1, name="Thần Thoại Giới", han_name="神話世界",
    tagline="Thần hệ, tín ngưỡng, thần cách và thần quốc.",
    tier=8, sim_cost=1800, power_family="divine",
    power_system=PowerSystem("than_he", "Thần hệ", REALMS, ("Thần lực", "Tín ngưỡng", "Thần tính", "Thần tinh")),
    currencies=make_currencies([("Đồng vàng cổ", 1), ("Thần tinh", 10_000)]),
    item_grades=("Cổ vật", "Thánh vật", "Thần khí", "Thần khí chủ thần"),
    item_categories=make_categories("Thần khí|Thánh vật|Thần huyết|Thần cách|Thần văn|Cổ vật|Di vật thần linh"),
    items=make_items("mythology", [("Cổ vật đền thờ", "Cổ vật", 0, 500), ("Thánh vật tế lễ", "Thánh vật", 1, 5_000), ("Thần văn sơ khai", "Thần văn", 2, 60_000)]),
    professions=make_professions("Tư tế|Anh hùng|Tín đồ|Thợ rèn thần|Tiên tri|Thi nhân|Chiến sĩ"),
    races=make_races([("Nhân loại", 1.0), ("Bán thần", 8.0), ("Linh thú thần thoại", 5.0)]),
    identities=make_identities([("Tín đồ thành kính", 30, 1), ("Hậu duệ anh hùng", 14, 3), ("Con của thần linh", 4, 4),
                                ("Tư tế đền thờ", 16, 2), ("Dân thường", 30, 1), ("Kẻ bị nguyền rủa", 6, 0)]),
    eras=("Thời đại các vị thần", "Thời đại anh hùng", "Hoàng hôn của thần", "Thần chiến"),
    faction_tiers=make_tiers("Tín đồ|Đền thờ|Giáo đoàn|Thần điện|Thần hệ|Thần quốc"),
    regions=("Núi thần", "Đền thờ cổ", "Thành bang", "Âm giới", "Biển cả thần thoại"),
    tech_grades=("Thần tính", "Thần văn", "Thần quyền", "Thần vực"),
    special_stats={"than_tinh": "Thần tính", "tin_nguong": "Tín ngưỡng", "than_luc": "Thần lực"},
    resources=("Thần lực", "Tín ngưỡng", "Thần tính", "Thần tinh"),
    rules={"max_turn_years": 100, "income_cap_base": 5_000, "supernatural": True, "death_permanent": True,
           "pantheons": ["Olympus", "Asgard", "Thần quốc Ai Cập", "Thiên đình phương Đông", "Mesopotamia"]},
    lifespan=LifespanRule(70, 110, "Thần tính kéo dài sinh mệnh; thần linh gần như bất tử."),
    combat_system="Thần quyền, thần vực, thần khí", survival_system="Tín ngưỡng suy giảm, thần chiến, lời nguyền",
    death_conditions=DEATHS + ("Thần lực cạn", "Bị lãng quên"), ending_types=ENDINGS + ("Thành tiên", "Trường sinh"),
    loadout_cap=2, max_import_grade_ratio=0.6,
)
