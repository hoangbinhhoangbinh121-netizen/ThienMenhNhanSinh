from worlds.shared.base_profile import (LifespanRule, PowerSystem, WorldAdapter, WorldProfile, make_categories,
                                        make_currencies, make_identities, make_items, make_professions, make_races,
                                        make_realms, make_tiers)
from worlds.shared.common import DEATHS, ENDINGS

REALMS = make_realms([("Người Thường", 70), ("Cường Hóa Giả", 90), ("Dị Năng Giả", 110), ("Tiến Hóa Giả", 150),
                      ("Thống Lĩnh", 200), ("Lãnh Chúa", 300), ("Siêu Phàm", 500), ("Thần Tính", 1_000)], minor=5)

PROFILE = WorldProfile(
    world_id=6, key="apocalypse", version=1, name="Tận Thế Giới", han_name="末日世界",
    tagline="Sinh tồn, căn cứ, tinh hạch và tiến hóa giả tưởng.",
    tier=6, sim_cost=1000, power_family="evolution",
    power_system=PowerSystem("tien_hoa", "Tiến hóa", REALMS, ("Tinh hạch", "Năng lượng"), "Hệ tiến hóa giả tưởng, không đồng nhất với tu tiên."),
    currencies=make_currencies([("Điểm căn cứ", 1), ("Phiếu trao đổi", 10), ("Tinh hạch", 1_000)]),
    item_grades=("Thô sơ", "Dùng được", "Chuyên dụng", "Quân dụng", "Công nghệ cao"),
    item_categories=make_categories("Thực phẩm|Nước sạch|Thuốc men|Nhiên liệu|Vật tư|Linh kiện|Năng lượng|Tinh hạch|Thiết bị sinh tồn|Trang bị phòng hộ|Công cụ|Thiết bị y tế|Máy móc|Thiết bị năng lượng|Trang bị công nghệ"),
    items=make_items("apocalypse", [("Lương khô", "Thực phẩm", 0, 5), ("Bình nước lọc", "Nước sạch", 0, 8), ("Băng gạc", "Thuốc men", 1, 20),
                                    ("Tinh hạch cấp 1", "Tinh hạch", 1, 500), ("Dao sinh tồn", "Công cụ", 1, 60), ("Máy phát điện mini", "Thiết bị năng lượng", 3, 800)]),
    professions=make_professions("Thợ máy|Y tế|Thợ săn|Thu gom|Nhà nghiên cứu|Chiến binh|Kỹ sư|Nhà nông"),
    races=make_races([("Con người", 1.0)]),
    identities=make_identities([("Người sống sót", 40, 1), ("Lính cũ", 12, 2), ("Nhân viên nghiên cứu", 10, 2), ("Trẻ mồ côi", 10, 0),
                                ("Con nhà giàu", 8, 3), ("Thành viên căn cứ", 14, 2), ("Nhà thám hiểm", 6, 1)]),
    eras=("Ngày đầu tận thế", "Năm thứ nhất", "Thời kỳ tiến hóa", "Thời kỳ tái thiết"),
    faction_tiers=make_tiers("Nhóm sinh tồn|Căn cứ nhỏ|Căn cứ lớn|Thành trì|Liên minh|Lãnh địa"),
    regions=("Thành phố đổ nát", "Căn cứ ngầm", "Vùng ngoại ô", "Khu công nghiệp", "Vùng cách ly"),
    tech_grades=("Cơ bản", "Tiến hóa", "Cao cấp", "Siêu phàm"),
    special_stats={"the_luc": "Thể lực", "sinh_ton": "Khả năng sinh tồn", "tien_hoa": "Mức tiến hóa", "thich_nghi": "Khả năng thích nghi"},
    resources=("Thực phẩm", "Nước sạch", "Thuốc men", "Nhiên liệu", "Vật tư", "Năng lượng"),
    rules={"max_turn_years": 1, "income_cap_base": 3_000, "supernatural": True, "death_permanent": True, "hunger": True},
    lifespan=LifespanRule(70, 100, "Tiến hóa kéo dài tuổi thọ nhưng sinh tồn khắc nghiệt."),
    combat_system="Vũ khí, dị năng, tác chiến căn cứ", survival_system="Thực phẩm, nước sạch, thuốc men, nhiễm biến dị",
    death_conditions=DEATHS + ("Nhiễm biến dị", "Đói khát"), ending_types=ENDINGS, loadout_cap=1, max_import_grade_ratio=0.4,
)


class Adapter(WorldAdapter):
    def baseline_hazard(self, age_years, lifespan_years):
        return max(super().baseline_hazard(age_years, lifespan_years), 0.012)  # tận thế luôn nguy hiểm
