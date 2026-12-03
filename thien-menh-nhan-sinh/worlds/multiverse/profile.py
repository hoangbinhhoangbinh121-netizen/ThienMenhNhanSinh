from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldProfile, make_categories, make_currencies,
                                        make_identities, make_items, make_professions, make_races, make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

# Hệ lữ hành giả là thiết lập mặc định của thế giới đa nguyên (có thể cấu hình lại).
REALMS = make_realms([("Lữ Khách", 90), ("Hành Giả", 150), ("Độ Giới Giả", 400), ("Giới Hành Giả", 1_500), ("Giới Chủ", 10_000)], minor=5)

PROFILE = WorldProfile(
    world_id=9, key="multiverse", version=1, name="Đa Nguyên Giới", han_name="多元世界",
    tagline="Nhiều nền văn minh, nhiều quy luật; không sức mạnh nào mặc định tương thích.",
    tier=9, sim_cost=2000, power_family="multi",
    power_system=PowerSystem("lu_hanh", "Lữ hành giả", REALMS, ("Giới tinh",), "Thích ứng và vượt qua ranh giới các giới."),
    currencies=make_currencies([("Điểm thông hành", 1), ("Giới tinh", 1_000)]),
    item_grades=("Thường", "Dị giới", "Giới bảo", "Giới khí tối thượng"),
    item_categories=make_categories("Di vật dị giới|Truyền thừa khác hệ|Giới tinh|Bản đồ giới|Thiết bị thích ứng"),
    items=make_items("multiverse", [("Bản đồ giới sơ cấp", "Bản đồ giới", 0, 300), ("Thiết bị thích ứng", "Thiết bị thích ứng", 1, 2_000), ("Mảnh di vật dị giới", "Di vật dị giới", 2, 30_000)]),
    professions=make_professions("Nhà thám hiểm giới|Người dẫn đường|Nhà nghiên cứu quy luật|Thương nhân liên giới|Chiến sĩ liên giới"),
    races=make_races([("Nhân loại", 1.0), ("Dị chủng", 2.0), ("Linh thể", 5.0)]),
    identities=make_identities([("Lữ khách lạc giới", 40, 1), ("Người dẫn đường", 20, 2), ("Hậu duệ liên giới", 10, 3), ("Nhà nghiên cứu", 20, 2), ("Trẻ mồ côi giới", 10, 0)]),
    eras=("Kỷ nguyên các giới giao thoa", "Thời kỳ giới vách mỏng", "Đại hỗn loạn liên giới"),
    faction_tiers=make_tiers("Đoàn lữ hành|Hội thám hiểm|Liên minh giới|Cổng giới|Hội đồng đa nguyên"),
    regions=("Cổng giới trung tâm", "Giới phụ tu tiên", "Giới phụ ma pháp", "Giới phụ tận thế", "Không gian đa chiều"),
    tech_grades=("Thường", "Dị giới", "Giới bảo", "Tối thượng"),
    special_stats={"thich_ung": "Khả năng thích ứng", "nhan_thuc_gioi": "Nhận thức giới"},
    rules={"max_turn_years": 20, "income_cap_base": 6_000, "supernatural": True, "death_permanent": True},
    lifespan=LifespanRule(80, 120, "Du hành giữa các giới làm biến đổi tuổi thọ."),
    combat_system="Thích nghi quy luật từng giới", survival_system="Lệch pha quy luật, lạc giới",
    death_conditions=DEATHS + ("Lạc giới", "Lệch pha quy luật"), ending_types=ENDINGS, loadout_cap=3, max_import_grade_ratio=0.5,
    extra={"sub_worlds": ["mortal", "wuxia", "cultivation", "magic", "fantasy", "apocalypse", "primordial", "mythology"]},
)
