"""Canonical Room Registry joining SQLite `khoa_co_khi.db` with `iuh_x03_waypoints.yaml`.

Read-only on both SQLite and YAML. Verifies the 14 Floor-3 navigable rooms,
`home` station, and non-navigable Floor-2 rooms (`X02.02`) at startup.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import sqlite3
import unicodedata
from typing import Optional, Sequence
import yaml


_ROOM_CODE_IN_NAME_RE = re.compile(r"\b(X\d{2}\.\d{2}[A-Z]?)\b", re.IGNORECASE)
_SPOKEN_ROOM_CODE_PATTERNS = (
    # e.g. "x03.01a", "x 03 01 a", "x3.1a", "x 3 cham 08", "x02.02", "x0308", "ich 3:08", "it 3:08"
    re.compile(
        r"\b(?:x|ich|it)\s*0?([23])\s*(?:[\.\-\s]|cham\s*)?0?(\d{1,2})\s*([ab])?\b",
        re.IGNORECASE,
    ),
)

_VI_NUMBER_WORDS = {
    "khong": "0",
    "mot": "1",
    "hai": "2",
    "ba": "3",
    "bon": "4",
    "tu": "4",
    "nam": "5",
    "sau": "6",
    "bay": "7",
    "tam": "8",
    "chin": "9",
    "muoi": "10",
    "muoi mot": "11",
    "muoi hai": "12",
}


def fold_vietnamese(text: str) -> str:
    """Lowercase, strip Vietnamese accents, and collapse punctuation/whitespace."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "d")
    norm = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    # Keep dots between digits temporarily for room code parsing if needed, or normalize spaces
    cleaned = re.sub(r"[^a-z0-9\.\s]", " ", stripped)
    return re.sub(r"\s+", " ", cleaned).strip()


def fold_tokens(text: str) -> str:
    """Fold Vietnamese text into space-separated alphanumeric tokens (no dots).

    Splits glued letter-digit tokens like 'CNC2' -> 'cnc 2' while preserving
    room code tokens like 'x03 01a' for ` _load_and_verify` filtering.
    """
    base = fold_vietnamese(text).replace(".", " ")
    base = re.sub(
        r"(?<!\bx)(?<!\bx0)(?<=[a-z])(?=\d)|(?<!\d\d)(?<=\d)(?=[a-z])",
        " ",
        base,
    )
    return re.sub(r"\s+", " ", base).strip()


def fold_tokens_preserve_honorifics(raw_lower: str) -> str:
    """Preserve accented 'thầy'/'cô' while folding given-name tokens for exact matching."""
    if not raw_lower:
        return ""
    marked = re.sub(r"(?<!\w)thầy(?!\w)", " zxthayxz ", raw_lower)
    marked = re.sub(r"(?<!\w)cô(?!\w)", " zxcoxz ", marked)
    folded = fold_tokens(marked)
    folded = re.sub(r"\bzxthayxz\b", "thầy", folded)
    folded = re.sub(r"\bzxcoxz\b", "cô", folded)
    return folded


def normalize_spoken_room_codes(folded: str) -> list[str]:
    """Extract canonical room codes (`X03.01A`, `X03.08`, `X02.02`) from folded STT."""
    if not folded:
        return []
    # Also convert "x không ba không một a" -> digits
    work = folded
    work = re.sub(
        r"\bx\s+khong\s+(hai|ba)\s+khong\s+(mot|hai|ba|bon|nam|sau|bay|tam|chin)(?:\s+([ab]))?\b",
        lambda m: (
            f"x0{'2' if m.group(1) == 'hai' else '3'}."
            f"0{_VI_NUMBER_WORDS[m.group(2)]}"
            f"{(m.group(3) or '')}"
        ),
        work,
    )
    work = re.sub(
        r"\bx\s+khong\s+(hai|ba)\s+(muoi\s+mot|muoi\s+hai|muoi)(?:\s+([ab]))?\b",
        lambda m: (
            f"x0{'2' if m.group(1) == 'hai' else '3'}."
            f"{_VI_NUMBER_WORDS[re.sub(r'\\s+', ' ', m.group(2))]}"
            f"{(m.group(3) or '')}"
        ),
        work,
    )

    codes: list[str] = []
    for pat in _SPOKEN_ROOM_CODE_PATTERNS:
        for match in pat.finditer(work):
            floor_num = int(match.group(1))
            room_num = int(match.group(2))
            suffix = (match.group(3) or "").upper()
            code = f"X{floor_num:02d}.{room_num:02d}{suffix}"
            if code not in codes:
                codes.append(code)
    return codes


@dataclass(frozen=True)
class RoomEntry:
    key: str  # waypoint destination_id (e.g. "truong_khoa") or "nonnav_x02_02"
    room_code: str  # e.g. "X03.01B", "HOME", "X02.02"
    display_name: str
    building: str
    floor: str
    navigable: bool
    pose: Optional[tuple[float, float, float]] = None
    corridor: str = ""
    function_desc: str = ""
    person_in_charge: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)
    staff_names: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class RoomMatch:
    status: str  # "EXACT" | "AMBIGUOUS" | "NONE"
    room: Optional[RoomEntry] = None
    candidates: tuple[RoomEntry, ...] = field(default_factory=tuple)
    matched_by: str = ""  # "room_code" | "staff_name" | "alias" | "home" | "anaphora"
    matched_person: str = ""


class RoomRegistry:
    """Read-only canonical registry joining SQLite `phong_ban` + `nhan_su` with YAML waypoints."""

    EXPECTED_FLOOR3_COUNT = 14

    def __init__(
        self,
        sqlite_path: str | Path,
        waypoints_yaml_path: str | Path,
    ) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.waypoints_yaml_path = Path(waypoints_yaml_path)
        self.map_id: str = ""
        self._by_key: dict[str, RoomEntry] = {}
        self._by_code: dict[str, RoomEntry] = {}
        self._load_and_verify()

    @classmethod
    def from_defaults(cls, sqlite_path: Optional[str | Path] = None) -> "RoomRegistry":
        import os
        from src import config

        db_path = Path(sqlite_path) if sqlite_path else Path(config.get_sqlite_db_path())
        env_yaml = os.getenv("ADAM_WAYPOINTS_YAML", "").strip()
        if env_yaml and Path(env_yaml).is_file():
            yaml_path = Path(env_yaml)
        else:
            repo_root = Path(__file__).resolve().parents[3]
            cfg_dir = repo_root / "ROS2" / "src" / "adam_bringup" / "config"
            real_yaml = cfg_dir / "floor_x3_waypoints.yaml"
            yaml_path = real_yaml if real_yaml.is_file() else (cfg_dir / "iuh_x03_waypoints.yaml")
        return cls(sqlite_path=db_path, waypoints_yaml_path=yaml_path)

    def _load_and_verify(self) -> None:
        if not self.waypoints_yaml_path.is_file():
            raise FileNotFoundError(f"Missing waypoints YAML: {self.waypoints_yaml_path}")
        if not self.sqlite_path.is_file():
            raise FileNotFoundError(f"Missing SQLite DB: {self.sqlite_path}")

        yaml_data = yaml.safe_load(self.waypoints_yaml_path.read_text(encoding="utf-8"))
        if not isinstance(yaml_data, dict) or "waypoints" not in yaml_data:
            raise ValueError(f"Invalid waypoints YAML structure: {self.waypoints_yaml_path}")
        self.map_id = str(yaml_data.get("map_id") or "iuh_x03_measured").strip()
        raw_waypoints: dict = yaml_data["waypoints"]

        # Map room_code -> (waypoint_key, waypoint_dict)
        code_to_wp: dict[str, tuple[str, dict]] = {}
        for wp_key, wp_val in raw_waypoints.items():
            if not isinstance(wp_val, dict):
                continue
            wp_name = str(wp_val.get("name") or "")
            m = _ROOM_CODE_IN_NAME_RE.search(wp_name) or _ROOM_CODE_IN_NAME_RE.search(str(wp_key))
            if m:
                code_to_wp[m.group(1).upper()] = (str(wp_key), wp_val)

        # Read SQLite read-only via URI
        uri = f"file:{self.sqlite_path.resolve()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            pb_rows = list(conn.execute("SELECT * FROM phong_ban ORDER BY id ASC"))
            ns_rows = list(conn.execute("SELECT * FROM nhan_su ORDER BY id ASC"))
        finally:
            conn.close()

        # Group staff names by phong_ban_id or explicit room code in phong_lam_viec
        staff_by_pb_id: dict[int, list[str]] = {}
        staff_by_code: dict[str, list[str]] = {}
        for ns in ns_rows:
            full_name = str(ns["ho_ten"] or "").strip()
            if not full_name:
                continue
            pb_id = ns["phong_ban_id"]
            if isinstance(pb_id, int):
                staff_by_pb_id.setdefault(pb_id, []).append(full_name)
            office_str = str(ns["phong_lam_viec"] or "")
            for code in normalize_spoken_room_codes(fold_vietnamese(office_str)):
                staff_by_code.setdefault(code, []).append(full_name)

        # Register "home" station
        if "home" not in raw_waypoints:
            raise ValueError("Missing mandatory 'home' waypoint in YAML")
        home_wp = raw_waypoints["home"]
        home_pose = tuple(float(v) for v in home_wp["pose"][:3])
        home_entry = RoomEntry(
            key="home",
            room_code="HOME",
            display_name=str(home_wp.get("name") or "Trạm xuất phát Homing"),
            building="Nhà X",
            floor="Lầu 3",
            navigable=True,
            pose=(home_pose[0], home_pose[1], home_pose[2]),
            corridor="north",
            aliases=("tram home", "tram xuat phat", "vi tri ban dau", "ve tram", "ve cho cu"),
        )
        self._by_key["home"] = home_entry
        self._by_code["HOME"] = home_entry

        navigable_floor3_count = 0
        for row in pb_rows:
            pb_id = int(row["id"])
            ma_phong = str(row["ma_phong"] or "").strip().upper()
            ten_vi = str(row["ten_tieng_viet"] or "").strip()
            ten_en = str(row["ten_tieng_anh"] or "").strip()
            toa_nha = str(row["toa_nha"] or "Nhà X").strip()
            tang = str(row["tang"] or "").strip()
            chuc_nang = str(row["chuc_nang"] or "").strip()
            nguoi_pt = str(row["nguoi_phu_trach"] or "").strip()
            raw_aliases = [
                a.strip() for a in str(row["aliases"] or "").split(",") if a.strip()
            ]
            # Filter out historical/conflicting room-number aliases in SQLite (e.g. x3.2 in X03.01B)
            # when they collide with real room numbers; explicit room code parser handles codes cleanly.
            from src.entity_resolver import expand_room_prefix_variants

            semantic_aliases: list[str] = []
            for item in [ten_vi, ten_en, *raw_aliases]:
                ft = fold_tokens(item)
                if not ft:
                    continue
                if re.fullmatch(r"x0?[23]\s*0?\d{1,2}[ab]?", ft):
                    continue
                for variant in expand_room_prefix_variants(ft):
                    if variant and variant not in semantic_aliases:
                        semantic_aliases.append(variant)

            staff_list = list(
                dict.fromkeys(
                    staff_by_pb_id.get(pb_id, []) + staff_by_code.get(ma_phong, [])
                )
            )

            if ma_phong in code_to_wp:
                wp_key, wp_val = code_to_wp[ma_phong]
                pose_list = wp_val["pose"]
                entry = RoomEntry(
                    key=wp_key,
                    room_code=ma_phong,
                    display_name=f"{ten_vi} ({ma_phong})",
                    building=toa_nha,
                    floor=tang or "Lầu 3",
                    navigable=True,
                    pose=(float(pose_list[0]), float(pose_list[1]), float(pose_list[2])),
                    corridor=str(wp_val.get("corridor") or ""),
                    function_desc=chuc_nang,
                    person_in_charge=nguoi_pt,
                    aliases=tuple(semantic_aliases),
                    staff_names=tuple(staff_list),
                )
                self._by_key[wp_key] = entry
                self._by_code[ma_phong] = entry
                navigable_floor3_count += 1
            else:
                nonnav_key = f"nonnav_{ma_phong.lower().replace('.', '_')}"
                entry = RoomEntry(
                    key=nonnav_key,
                    room_code=ma_phong,
                    display_name=f"{ten_vi} ({ma_phong})",
                    building=toa_nha,
                    floor=tang or "Lầu 2",
                    navigable=False,
                    pose=None,
                    corridor="",
                    function_desc=chuc_nang,
                    person_in_charge=nguoi_pt,
                    aliases=tuple(semantic_aliases),
                    staff_names=tuple(staff_list),
                )
                self._by_key[nonnav_key] = entry
                self._by_code[ma_phong] = entry

        expected_wp_keys = {wp_key for wp_key, _ in code_to_wp.values()}
        actual_wp_keys = {r.key for r in self._by_key.values() if r.navigable and r.key != "home"}
        if navigable_floor3_count != self.EXPECTED_FLOOR3_COUNT or actual_wp_keys != expected_wp_keys:
            raise RuntimeError(
                f"RoomRegistry 1-to-1 audit failed: expected {self.EXPECTED_FLOOR3_COUNT} "
                f"Floor-3 rooms ({sorted(expected_wp_keys)}), got {navigable_floor3_count} "
                f"({sorted(actual_wp_keys)})"
            )

    def get_by_key(self, key: str) -> Optional[RoomEntry]:
        return self._by_key.get(key)

    def get_by_code(self, room_code: str) -> Optional[RoomEntry]:
        return self._by_code.get((room_code or "").strip().upper())

    def all_rooms(self, *, navigable_only: bool = False) -> list[RoomEntry]:
        items = [r for r in self._by_key.values() if r.key != "home"]
        if navigable_only:
            items = [r for r in items if r.navigable]
        return items

    @property
    def home_pose(self) -> tuple[float, float, float]:
        home = self._by_key["home"]
        assert home.pose is not None
        return home.pose

    def resolve(self, text: str) -> RoomMatch:
        """Resolve a Vietnamese utterance to an exact room, ambiguity set, or NONE."""
        if not text or not text.strip():
            return RoomMatch(status="NONE")

        folded_with_dots = fold_vietnamese(text)
        folded_tok = fold_tokens(text)
        padded = f" {folded_tok} "

        # 1. Explicit room code match (highest confidence: X03.01A, X3.8, X02.02, ...)
        codes = normalize_spoken_room_codes(folded_with_dots)
        matched_code_rooms = [
            self._by_code[c] for c in codes if c in self._by_code
        ]
        if len(matched_code_rooms) == 1:
            return RoomMatch(
                status="EXACT",
                room=matched_code_rooms[0],
                matched_by="room_code",
            )
        if len(matched_code_rooms) > 1:
            return RoomMatch(
                status="AMBIGUOUS",
                candidates=tuple(matched_code_rooms),
                matched_by="room_code",
            )

        # 2. Explicit Home station match (only on explicit station phrases)
        for home_alias in self._by_key["home"].aliases:
            if f" {home_alias} " in padded:
                return RoomMatch(
                    status="EXACT",
                    room=self._by_key["home"],
                    matched_by="home",
                )

        # 3. Faculty / Staff name match ("phòng thầy Nam", "gặp cô Mỹ Dung", "thầy Đặng Hoàng Minh")
        # Guard strictly against accent-stripped collisions ("có" -> "co", "thấy" -> "thay")!
        raw_lower = text.lower()
        has_accented_honorific = bool(
            re.search(
                r"(?<!\w)(?:thầy|cô|tiến\s+sĩ|thạc\s+sĩ|phó\s+giáo\s+sư|giáo\s+sư|pgs\.?|ts\.?|ths\.?)\s+\w+",
                raw_lower,
            )
        )
        has_context_unaccented_honorific = bool(
            re.search(r"\b(?:phong|gap|tim|hoi)\s+(?:thay|co|pgs|ts|ths)\s+[a-z0-9]+\b", folded_tok)
        )
        has_verified_honorific = has_accented_honorific or has_context_unaccented_honorific

        staff_hits: list[tuple[int, RoomEntry, str]] = []
        for room in self.all_rooms(navigable_only=False):
            for staff_name in room.staff_names:
                staff_ft = fold_tokens(staff_name)
                parts = staff_ft.split()
                if not parts:
                    continue
                # Full 3+ token name (e.g. "dang hoang minh", "nguyen ngoc phuong")
                if len(parts) >= 3 and f" {staff_ft} " in padded:
                    staff_hits.append((len(parts) + 4, room, staff_name))
                    continue
                if has_verified_honorific:
                    if len(parts) >= 2:
                        last2 = f"{parts[-2]} {parts[-1]}"
                        if f" {last2} " in padded:
                            staff_hits.append((4, room, staff_name))
                            continue
                    if len(parts[-1]) >= 3:
                        if (
                            re.search(
                                rf"(?<!\w)(?:thầy|cô|tiến\s+sĩ|thạc\s+sĩ|pgs\.?|ts\.?|ths\.?)\s+(?:\w+\s+)?{re.escape(parts[-1])}\b",
                                fold_tokens_preserve_honorifics(raw_lower),
                            )
                            or re.search(
                                rf"\b(?:phong|gap|tim|hoi)\s+(?:thay|co|pgs|ts|ths)\s+(?:[a-z0-9]+\s+)?{re.escape(parts[-1])}\b",
                                folded_tok,
                            )
                        ):
                            staff_hits.append((2, room, staff_name))

        if staff_hits:
            staff_hits.sort(key=lambda item: item[0], reverse=True)
            best_score = staff_hits[0][0]
            top_rooms: list[RoomEntry] = []
            top_person = staff_hits[0][2]
            for score, r_entry, _p in staff_hits:
                if score == best_score and r_entry not in top_rooms:
                    top_rooms.append(r_entry)
            if len(top_rooms) == 1:
                return RoomMatch(
                    status="EXACT",
                    room=top_rooms[0],
                    matched_by="staff_name",
                    matched_person=top_person,
                )
            return RoomMatch(
                status="AMBIGUOUS",
                candidates=tuple(top_rooms),
                matched_by="staff_name",
            )

        # 4. Known multi-room generic phrases ("phó trưởng khoa" without literal A/B, "phòng cnc" without 1/2)
        # Note: Check `raw_lower` for literal ASCII "a"/"b" so polite particle "ạ" (folded to "a")
        # never triggers false navigation to X03.02A!
        has_literal_vice_dean_ab = bool(
            re.search(r"(?<!\w)(?:phó\s+trưởng\s+khoa|pho\s+truong\s+khoa|phó\s+khoa|pho\s+khoa)\s+[ab](?!\w)", raw_lower)
        )
        if (
            (" pho truong khoa " in padded or " pho khoa " in padded)
            and not has_literal_vice_dean_ab
        ):
            cands = tuple(
                r
                for r in (
                    self._by_code.get("X03.02A"),
                    self._by_code.get("X03.02B"),
                )
                if r is not None
            )
            if len(cands) == 2:
                return RoomMatch(status="AMBIGUOUS", candidates=cands, matched_by="alias")

        if (
            (" phong cnc " in padded or " xuong cnc " in padded or " thuc hanh cnc " in padded)
            and " cnc 1 " not in padded
            and " cnc 2 " not in padded
            and " cnc mot " not in padded
            and " cnc hai " not in padded
        ):
            cands = tuple(
                r
                for r in (
                    self._by_code.get("X03.09"),
                    self._by_code.get("X03.11"),
                )
                if r is not None
            )
            if len(cands) == 2:
                return RoomMatch(status="AMBIGUOUS", candidates=cands, matched_by="alias")

        # Handle spoken Vietnamese number suffix for CNC 1 / CNC 2
        if " cnc mot " in padded and "X03.09" in self._by_code:
            return RoomMatch(status="EXACT", room=self._by_code["X03.09"], matched_by="alias")
        if " cnc hai " in padded and "X03.11" in self._by_code:
            return RoomMatch(status="EXACT", room=self._by_code["X03.11"], matched_by="alias")

        # 5. Longest phrase alias match across all registered rooms
        alias_hits: list[tuple[int, int, RoomEntry]] = []
        for room in self.all_rooms(navigable_only=False):
            best_room_len = 0
            best_char_len = 0
            for alias in room.aliases:
                if not alias:
                    continue
                if f" {alias} " in padded:
                    tok_count = len(alias.split())
                    if (tok_count, len(alias)) > (best_room_len, best_char_len):
                        best_room_len = tok_count
                        best_char_len = len(alias)
            if best_room_len > 0:
                alias_hits.append((best_room_len, best_char_len, room))

        if not alias_hits:
            return RoomMatch(status="NONE")

        alias_hits.sort(key=lambda item: (item[0], item[1]), reverse=True)
        top_tok, top_char, _ = alias_hits[0]
        winners = [
            item[2]
            for item in alias_hits
            if item[0] == top_tok and abs(item[1] - top_char) <= 2
        ]
        # Disambiguate "bộ môn cơ điện tử" vs "ptn cơ điện tử":
        if len(winners) == 1:
            return RoomMatch(status="EXACT", room=winners[0], matched_by="alias")
        return RoomMatch(
            status="AMBIGUOUS",
            candidates=tuple(winners),
            matched_by="alias",
        )

    @staticmethod
    def format_ambiguity_prompt(candidates: Sequence[RoomEntry]) -> str:
        """Build a concise Vietnamese clarification prompt for ambiguous room matches."""
        labels = [c.display_name for c in candidates[:3]]
        if len(labels) == 2:
            return f"Dạ anh/chị muốn em dẫn đến {labels[0]} hay {labels[1]} ạ?"
        joined = ", ".join(labels[:-1]) + f" hay {labels[-1]}"
        return f"Dạ anh/chị muốn em dẫn đến {joined} ạ?"

    @staticmethod
    def format_non_navigable_guidance(room: RoomEntry) -> str:
        """Build verbal guidance for rooms on another floor (e.g., X02.02 on Floor 2)."""
        return (
            f"Dạ {room.display_name} nằm ở {room.floor} {room.building}, còn em hiện chỉ di chuyển "
            f"trên Lầu 3. Anh/chị vui lòng đi cầu thang bộ hoặc thang máy sảnh giữa {room.building} "
            f"xuống {room.floor} là tới ngay ạ."
        )
