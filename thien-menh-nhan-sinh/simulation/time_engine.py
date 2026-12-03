"""Time Engine duy nhất của toàn hệ thống. 1 năm = 12 tháng × 30 ngày."""
from __future__ import annotations

from worlds.shared.item_ids import slugify

SECOND, MINUTE, HOUR, DAY = 1, 60, 3600, 86400
MONTH = 30 * DAY
YEAR = 12 * MONTH
DECADE, CENTURY = 10 * YEAR, 100 * YEAR

UNITS = {"giay": SECOND, "phut": MINUTE, "gio": HOUR, "ngay": DAY, "thang": MONTH, "nam": YEAR, "thap_ky": DECADE, "the_ky": CENTURY}
UNIT_NAMES = {"giay": "giây", "phut": "phút", "gio": "giờ", "ngay": "ngày", "thang": "tháng", "nam": "năm", "thap_ky": "thập kỷ", "the_ky": "thế kỷ"}
_ALIAS = {"second": "giay", "seconds": "giay", "minute": "phut", "minutes": "phut", "hour": "gio", "hours": "gio", "day": "ngay", "days": "ngay",
          "month": "thang", "months": "thang", "year": "nam", "years": "nam", "decade": "thap_ky", "century": "the_ky", "thap_ki": "thap_ky", "the_ki": "the_ky"}


class TimeError(ValueError):
    pass


class TimeEngine:
    def normalize_unit(self, unit: str) -> str:
        u = slugify(str(unit))
        u = _ALIAS.get(u, u)
        if u not in UNITS:
            raise TimeError(f"Đơn vị thời gian không hợp lệ: {unit!r}")
        return u

    def to_seconds(self, amount: float, unit: str) -> int:
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise TimeError("Số lượng thời gian không hợp lệ") from None
        if amount != amount or amount <= 0:
            raise TimeError("Thời gian phải > 0")
        return max(1, int(amount * UNITS[self.normalize_unit(unit)]))

    def validate_cost(self, seconds: int, *, max_seconds: int, remaining_seconds: int | None = None) -> int:
        """Ép thời gian của một hành động vào khoảng hợp lý (không vượt trần/tuổi thọ còn lại)."""
        if seconds < 1:
            raise TimeError("Hành động phải tốn ít nhất 1 giây")
        s = min(seconds, max_seconds)
        if remaining_seconds is not None:
            s = min(s, max(1, remaining_seconds))
        return s

    def advance(self, current: int, delta: int) -> int:
        if delta < 0:
            raise TimeError("Không thể quay ngược thời gian")
        return current + delta

    def age_parts(self, seconds: int) -> tuple[int, int, int]:
        y, rem = divmod(seconds, YEAR)
        m, rem = divmod(rem, MONTH)
        return y, m, rem // DAY

    def format_age(self, seconds: int) -> str:
        y, m, d = self.age_parts(seconds)
        if y == 0 and m == 0:
            return f"{d} ngày tuổi"
        return f"{y} tuổi {m} tháng" if m else f"{y} tuổi"

    def format_duration(self, seconds: int) -> str:
        for key in ("the_ky", "thap_ky", "nam", "thang", "ngay", "gio", "phut"):
            if seconds >= UNITS[key]:
                n = seconds / UNITS[key]
                return f"{n:.0f} {UNIT_NAMES[key]}" if n >= 10 or n == int(n) else f"{n:.1f} {UNIT_NAMES[key]}"
        return f"{seconds} giây"

    def calendar(self, seconds: int, era_start_year: int = 1) -> str:
        y, m, d = self.age_parts(seconds)
        return f"Năm {era_start_year + y}, tháng {m + 1}, ngày {d + 1}"

    def years_between(self, a: int, b: int) -> float:
        return (b - a) / YEAR
