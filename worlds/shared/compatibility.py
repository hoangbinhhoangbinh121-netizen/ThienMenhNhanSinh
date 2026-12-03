"""Compatibility Engine – quyết định tài sản của thế giới A có dùng được ở thế giới B không."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field

from character.models import CharacterState
from worlds.shared.base_profile import WorldProfile


class Level(enum.IntEnum):
    NONE = 0
    MEMORY_ONLY = 1
    KNOWLEDGE_ONLY = 2
    PARTIAL = 3
    FULL = 4


LEVEL_NAMES = {
    Level.FULL: "Tương thích hoàn toàn",
    Level.PARTIAL: "Tương thích một phần",
    Level.KNOWLEDGE_ONLY: "Chỉ lưu giữ tri thức",
    Level.MEMORY_ONLY: "Chỉ lưu giữ ký ức",
    Level.NONE: "Không thể sử dụng",
}
_L = {"F": Level.FULL, "P": Level.PARTIAL, "K": Level.KNOWLEDGE_ONLY, "M": Level.MEMORY_ONLY, "N": Level.NONE}
LEVEL_FROM_STR = {"full": Level.FULL, "partial": Level.PARTIAL, "knowledge": Level.KNOWLEDGE_ONLY,
                  "memory": Level.MEMORY_ONLY, "none": Level.NONE}

# họ sức mạnh nguồn -> họ đích
_FAMILIES = ["mundane", "martial", "qi", "dao", "mana", "aura", "evolution", "divine", "multi"]
_MATRIX_ROWS = {  #            mun  mar  qi   dao  mana aura evo  div  multi
    "mundane":   "F F F F F F F F F",
    "martial":   "P F P K K P P K P",
    "qi":        "K P F P K K M K P",
    "dao":       "K K P F K K M P P",
    "mana":      "K M K K F P K P P",
    "aura":      "P P K K P F K K P",
    "evolution": "K K M M K K F M P",
    "divine":    "K M K P P K M F P",
    "multi":     "P P P P P P P P F",
}
MATRIX: dict[tuple[str, str], Level] = {}
for _src, _row in _MATRIX_ROWS.items():
    for _dst, _c in zip(_FAMILIES, _row.split()):
        MATRIX[(_src, _dst)] = _L[_c]

KIND_MAX = {"item": Level.FULL, "technique": Level.FULL, "skill": Level.FULL, "knowledge": Level.KNOWLEDGE_ONLY,
            "physique": Level.PARTIAL, "bloodline": Level.PARTIAL, "title": Level.MEMORY_ONLY}


@dataclass(frozen=True)
class AssetDescriptor:
    kind: str  # item | technique | skill | knowledge | physique | bloodline | title
    key: str
    name: str
    world_key: str
    family: str
    grade: int = 0
    max_grade: int = 1
    cross_world: bool = True
    is_currency: bool = False
    min_target_rank: int = 0
    tags: tuple[str, ...] = ()


@dataclass
class CompatResult:
    level: Level
    power_ratio: float = 0.0
    reasons: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return self.level >= Level.PARTIAL

    @property
    def label(self) -> str:
        return LEVEL_NAMES[self.level]


class CompatibilityEngine:
    def evaluate(self, asset: AssetDescriptor, target: WorldProfile, character: CharacterState | None = None) -> CompatResult:
        reasons: list[str] = []
        if asset.world_key == target.key:
            return CompatResult(Level.FULL, 1.0, ["Cùng thế giới nguồn gốc."])
        if asset.is_currency:
            return CompatResult(Level.NONE, 0.0, ["Tiền tệ của một thế giới không có giá trị ở thế giới khác."])
        if not asset.cross_world:
            return CompatResult(Level.NONE, 0.0, ["Tài sản bị khoá, không cho xuyên thế giới."])

        level = MATRIX.get((asset.family, target.power_family), Level.KNOWLEDGE_ONLY)
        override = target.accepts_overrides.get(asset.family)
        if override:
            level = LEVEL_FROM_STR[override]
        reasons.append(f"Hệ '{asset.family}' → hệ '{target.power_family}': {LEVEL_NAMES[level]}.")

        level = min(level, KIND_MAX.get(asset.kind, Level.FULL))

        # thế giới không có hệ sức mạnh (phàm tục): sức mạnh chỉ còn là tri thức
        if target.power_system is None and asset.family != "mundane" and (asset.grade > 0 or asset.kind in ("physique", "bloodline")):
            if level > Level.KNOWLEDGE_ONLY:
                level = Level.KNOWLEDGE_ONLY
                reasons.append("Thế giới đích không có hệ sức mạnh: chỉ giữ được tri thức, không dùng được sức mạnh.")
            if asset.kind in ("physique", "bloodline"):
                level = Level.MEMORY_ONLY
                reasons.append("Thể chất/huyết mạch không thể thức tỉnh ở thế giới phàm tục.")

        # giới hạn theo cảnh giới nhân vật đích
        if character is not None and level == Level.PARTIAL and character.realm_rank < asset.min_target_rank:
            level = Level.KNOWLEDGE_ONLY
            reasons.append("Cảnh giới hiện tại chưa đủ để vận dụng, tạm chuyển thành tri thức.")

        ratio = 0.0
        if level == Level.FULL:
            ratio = 1.0
        elif level == Level.PARTIAL:
            frac = asset.grade / max(asset.max_grade, 1)
            ratio = max(0.1, min(1.0, target.max_import_grade_ratio / max(frac, 0.01), 0.7))
            if frac >= 0.7:
                ratio = min(ratio, 0.35)
                reasons.append("Phẩm cấp rất cao: sức mạnh bị thế giới đích áp chế.")
        return CompatResult(level, round(ratio, 2), reasons)
