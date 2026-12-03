from worlds.shared.base_profile import (LifespanRule, WorldProfile, make_categories, make_currencies, make_identities,
                                        make_items, make_professions, make_races, make_realms, make_tiers, PowerSystem)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([("Luyện Thể", 70), ("Tam Lưu Võ Giả", 75), ("Nhị Lưu Võ Giả", 80), ("Nhất Lưu Võ Giả", 90),
                      ("Hậu Thiên", 100), ("Tiên Thiên", 130), ("Tông Sư", 160), ("Đại Tông Sư", 200), ("Võ Đạo Chí Tôn", 260)], minor=3)

PROFILE = WorldProfile(
    world_id=2, key="wuxia", version=1, name="Võ Hiệp Giới", han_name="武俠界",
    tagline="Giang hồ ân oán, môn phái, nội công tâm pháp.",
    tier=2, sim_cost=300, power_family="martial",
    power_system=PowerSystem("vo_dao", "Võ đạo", REALMS, ("Nội lực",), "Hệ võ đạo riêng của giang hồ."),
    currencies=make_currencies([("Đồng tiền", 1), ("Bạc lượng", 1_000), ("Hoàng kim", 10_000)])
    + make_currencies([("Ngân phiếu", 100_000)], kind="paper"),
    item_grades=("Phàm", "Lương", "Danh", "Thần binh", "Tuyệt thế"),
    item_categories=make_categories("Kiếm|Đao|Thương|Quyền sáo|Ám khí|Độc dược|Giải dược|Võ học bí tịch|Nội công tâm pháp|Thảo dược|Linh dược võ lâm"),
    items=make_items("wuxia", [("Trường kiếm sắt", "Kiếm", 1, 3000), ("Phi tiêu", "Ám khí", 0, 100), ("Kim sang dược", "Giải dược", 1, 500),
                               ("Hắc Ngọc Đoạn Tục Cao", "Linh dược võ lâm", 3, 50000), ("Thái Tổ Trường Quyền", "Võ học bí tịch", 1, 8000)]),
    professions=make_professions("Võ giả|Kiếm khách|Đao khách|Y sư|Độc sư|Thợ rèn|Thương nhân|Sát thủ|Tiêu sư"),
    races=make_races([("Con người", 1.0)]),
    identities=make_identities([("Con cháu thế gia", 10, 4), ("Người bình thường", 30, 2), ("Trẻ mồ côi", 12, 0),
                                ("Đệ tử môn phái", 20, 2), ("Con em võ lâm", 12, 3), ("Thương nhân", 8, 3), ("Người mang huyết cừu", 8, 1)]),
    eras=("Võ lâm thịnh thế", "Chính tà đại chiến", "Triều đại loạn lạc", "Minh chủ tranh bá"),
    faction_tiers=make_tiers("Giang hồ lẻ|Tiêu cục|Bang hội|Môn phái|Đại phái|Minh chủ võ lâm"),
    regions=("Thành trấn", "Núi non môn phái", "Giang hồ hành lộ", "Sa mạc biên ải", "Đảo ngoài khơi"),
    tech_grades=("Hạ thừa", "Trung thừa", "Thượng thừa", "Tuyệt học", "Chí tôn"),
    special_stats={"noi_luc": "Nội lực", "than_phap": "Thân pháp", "can_cot": "Căn cốt"},
    rules={"max_turn_years": 3, "income_cap_base": 30_000, "supernatural": False, "death_permanent": True},
    lifespan=LifespanRule(65, 110, "Nội công tâm pháp kéo dài tuổi thọ theo cảnh giới."),
    combat_system="Chiêu thức + nội lực + thân pháp", survival_system="Thương tích, trúng độc, truy sát",
    death_conditions=DEATHS + ("Tẩu hỏa nhập ma",), ending_types=ENDINGS, loadout_cap=2, max_import_grade_ratio=0.5,
)
