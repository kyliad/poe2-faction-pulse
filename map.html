import datetime
import json
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "castles_data.json"
HISTORY_FILE = BASE_DIR / "castles_history.json"
USER_AGENT = "PoE2-Faction-War-Pulse/3.3 (github-pages-castle-power)"

LEAGUES = [
    {"id": "Conquerors of Wraeclast", "label": "Softcore Trade"},
    {"id": "HC Conquerors of Wraeclast", "label": "Hardcore Trade"},
    {"id": "SSF Conquerors of Wraeclast", "label": "SSF Softcore"},
    {"id": "HC SSF Conquerors of Wraeclast", "label": "HC SSF"},
]

FACTIONS = ("Ezomyte", "Maraketh", "Karui")
MAX_LIVE_HISTORY_POINTS = 168     # 7 days inside castles_data.json
MAX_ARCHIVE_TIMELINE = 2500       # ~104 days hourly inside castles_history.json
MAX_ARCHIVE_EVENTS = 2500         # Latest 2,500 war events per league

# Verified piecewise-linear anchor table: (castles_held, full_100pct_power)
POWER_ANCHORS = [
    (10, 8_285_714),
    (20, 4_000_000),
    (30, 1_000_000),
    (40, 700_000),
    (50, 400_000),
    (60, 300_000),
]


def estimate_faction_max_power(castles_held: int) -> int:
    """Interpolate a faction's 100% Full Castle Power from its held castle count N."""
    n = max(1, int(castles_held))
    if n <= POWER_ANCHORS[0][0]:
        n0, p0 = POWER_ANCHORS[0]
        n1, p1 = POWER_ANCHORS[1]
        slope = (p1 - p0) / (n1 - n0)
        return int(round(p0 + (n - n0) * slope))
    for i in range(len(POWER_ANCHORS) - 1):
        n0, p0 = POWER_ANCHORS[i]
        n1, p1 = POWER_ANCHORS[i + 1]
        if n0 <= n <= n1:
            t = (n - n0) / (n1 - n0)
            return int(round(p0 + t * (p1 - p0)))
    # Above 60 castles: gentle decay floored at 100,000
    n_last, p_last = POWER_ANCHORS[-1]
    return max(100_000, int(round(p_last - (n - n_last) * 5_000)))


def http_get_json(url: str, timeout: int = 15) -> tuple[int, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.getcode(), json.loads(raw)
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


def load_json_file(path: Path, default: dict) -> dict:
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def parse_iso(iso_str: str) -> datetime.datetime | None:
    if not iso_str:
        return None
    try:
        return datetime.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    except Exception:
        return None


def mins_between(start_iso: str, end_dt: datetime.datetime) -> int | None:
    start_dt = parse_iso(start_iso)
    if not start_dt:
        return None
    diff = int(round((end_dt - start_dt).total_seconds() / 60.0))
    return max(0, diff)


def pick(obj: dict, *keys: str, default: Any = None) -> Any:
    if not isinstance(obj, dict):
        return default
    lower_map = {k.lower(): v for k, v in obj.items()}
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
        lk = key.lower()
        if lk in lower_map and lower_map[lk] is not None:
            return lower_map[lk]
    return default


def to_num_or_none(val: Any) -> int | float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return int(f) if f.is_integer() else f
    except Exception:
        return None


def normalize_faction(val: Any) -> str:
    if isinstance(val, dict):
        val = pick(val, "name", "id", "faction", default="")
    s = str(val or "").strip().lower()
    if "ezom" in s:
        return "Ezomyte"
    if "mara" in s:
        return "Maraketh"
    if "karu" in s:
        return "Karui"
    return "Unclaimed"


def normalize_owner(raw_castle: dict) -> str:
    val = pick(
        raw_castle,
        "account",
        "account_name",
        "accountName",
        "owner",
        "owner_account",
        "ownerAccount",
        "holder",
        default="",
    )
    if isinstance(val, dict):
        name = pick(val, "name", "accountName", "account_name", "id", default="")
        disc = pick(val, "discriminator", "tag", default="")
        if name and disc and "#" not in str(name):
            return f"{name}#{disc}"
        return str(name or "Unclaimed").strip()
    s = str(val or "").strip()
    return s if s else "Unclaimed"


def normalize_timestamp(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, (int, float)):
        ts = val / 1000.0 if val > 10_000_000_000 else val
        try:
            return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return ""
    s = str(val).strip()
    if s.isdigit():
        return normalize_timestamp(int(s))
    return s


def normalize_flags(raw_castle: dict) -> tuple[bool, bool, list[str]]:
    blood_moon = False
    under_attack = False
    extra_flags: list[str] = []

    raw_flags = pick(raw_castle, "flags", "status_flags", "statusFlags", "state", default=None)
    if isinstance(raw_flags, dict):
        if raw_flags.get("BloodMoon"):
            blood_moon = True
        if raw_flags.get("UnderAttack"):
            under_attack = True
        for k, v in raw_flags.items():
            if not v or k in ("BloodMoon", "UnderAttack"):
                continue
            kl = str(k).lower().replace("_", " ").replace("-", " ")
            if "blood" in kl and "moon" in kl:
                blood_moon = True
            elif "attack" in kl or "siege" in kl:
                under_attack = True
            else:
                extra_flags.append(str(k))
    elif isinstance(raw_flags, list):
        for f in raw_flags:
            fs = str(f).strip()
            fl = fs.lower().replace("_", " ").replace("-", " ")
            if "blood" in fl and "moon" in fl:
                blood_moon = True
            elif "attack" in fl or "siege" in fl:
                under_attack = True
            elif fs:
                extra_flags.append(fs)
    elif isinstance(raw_flags, str) and raw_flags.strip():
        fl = raw_flags.lower()
        if "blood" in fl:
            blood_moon = True
        if "attack" in fl or "siege" in fl:
            under_attack = True

    if bool(pick(raw_castle, "BloodMoon", "blood_moon", "bloodMoon", "is_blood_moon", default=False)):
        blood_moon = True
    if bool(pick(raw_castle, "UnderAttack", "under_attack", "underAttack", "is_under_attack", default=False)):
        under_attack = True

    return blood_moon, under_attack, extra_flags


def extract_ggg_last_update(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    meta = payload.get("meta")
    if isinstance(meta, dict):
        return normalize_timestamp(pick(meta, "last_update", "lastUpdate", "updated_at", default=""))
    if isinstance(meta, list):
        for entry in meta:
            if isinstance(entry, dict):
                ts = normalize_timestamp(pick(entry, "last_update", "lastUpdate", "updated_at", default=""))
                if ts:
                    return ts
    return ""


def extract_raw_castle_list(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("data", "castles", "entries", "nodes", "strongholds"):
            if isinstance(payload.get(key), list):
                return [x for x in payload[key] if isinstance(x, dict)]
        dict_vals = []
        for k, v in payload.items():
            if isinstance(v, dict) and k != "meta":
                item = dict(v)
                item.setdefault("_key_index", k)
                dict_vals.append(item)
        if dict_vals:
            return dict_vals
    return []


def normalize_castles(payload: Any) -> tuple[list[dict], list[str]]:
    raw_list = extract_raw_castle_list(payload)
    detected_fields = sorted(list(raw_list[0].keys())) if raw_list else []

    parsed: list[dict] = []
    raw_strengths: list[float] = []

    for pos, item in enumerate(raw_list):
        idx_raw = pick(item, "index", "castle_index", "castleIndex", "id", "_key_index", default=pos)
        try:
            idx = int(idx_raw)
        except Exception:
            idx = pos

        faction = normalize_faction(
            pick(item, "faction", "owner_faction", "ownerFaction", "current_faction", default="")
        )
        castle_type = pick(item, "castle_type", "castleType", "type", "tier", "kind", default="Castle")
        if isinstance(castle_type, dict):
            castle_type = pick(castle_type, "name", "id", default="Castle")
        castle_type = str(castle_type or "Castle").strip()

        block_x = to_num_or_none(pick(item, "block_x", "blockX", "x", default=None))
        block_y = to_num_or_none(pick(item, "block_y", "blockY", "y", default=None))

        raw_block = pick(item, "block", "castle_block", "castleBlock", "atlas_block", default=None)
        if block_x is not None and block_y is not None:
            block_str = f"{block_x}, {block_y}"
        elif isinstance(raw_block, dict):
            block_x = to_num_or_none(pick(raw_block, "x", "block_x", default=None))
            block_y = to_num_or_none(pick(raw_block, "y", "block_y", default=None))
            block_str = f"{block_x}, {block_y}" if (block_x is not None and block_y is not None) else json.dumps(raw_block, separators=(",", ":"))
        else:
            block_str = str(raw_block) if raw_block is not None else ""

        strength_raw = pick(
            item,
            "relative_strength",
            "relativeStrength",
            "strength",
            "power_percent",
            "powerPercent",
            "power",
            default=0.0,
        )
        try:
            strength_val = float(strength_raw)
        except Exception:
            strength_val = 0.0
        raw_strengths.append(strength_val)

        cmd_raw = pick(
            item,
            "commanders",
            "stationed_commanders",
            "stationedCommanders",
            "commander_count",
            "commanderCount",
            default=0,
        )
        if isinstance(cmd_raw, list):
            commanders = len(cmd_raw)
        else:
            try:
                commanders = int(cmd_raw)
            except Exception:
                commanders = 0

        adj_raw = pick(
            item,
            "adjacent_castle_indices",
            "adjacentCastleIndices",
            "adjacent_castles",
            "adjacentCastles",
            "adjacent",
            "neighbours",
            "neighbors",
            "connections",
            default=[],
        )
        adjacent: list[int] = []
        if isinstance(adj_raw, list):
            for a in adj_raw:
                try:
                    adjacent.append(int(a["index"] if isinstance(a, dict) else a))
                except Exception:
                    pass

        captured_at = normalize_timestamp(
            pick(item, "captured", "captured_at", "capturedAt", "capture_time", "captureTime", "timestamp", default="")
        )
        owner = normalize_owner(item)
        blood_moon, under_attack, extra_flags = normalize_flags(item)

        parsed.append(
            {
                "index": idx,
                "name": str(pick(item, "name", "castle_name", "castleName", default=f"Castle #{idx}")),
                "faction": faction,
                "castle_type": castle_type,
                "block_x": block_x,
                "block_y": block_y,
                "block": block_str,
                "owner": owner,
                "captured_at": captured_at,
                "strength_raw": strength_val,
                "commanders": commanders,
                "adjacent": sorted(set(adjacent)),
                "blood_moon": blood_moon,
                "under_attack": under_attack,
                "extra_flags": extra_flags,
            }
        )

    max_s = max(raw_strengths) if raw_strengths else 0.0
    is_ratio = 0.0 < max_s <= 1.0
    for c in parsed:
        val = c.pop("strength_raw")
        c["strength_pct"] = round(val * 100.0, 2) if is_ratio else round(val, 2)

    # Compute faction castle counts to derive exact garrison & siege required power
    faction_counts = Counter(c["faction"] for c in parsed if c["faction"] in FACTIONS)
    faction_max_power = {
        f: estimate_faction_max_power(faction_counts[f]) for f in FACTIONS if faction_counts[f] > 0
    }

    by_idx = {c["index"]: c for c in parsed}
    for c in parsed:
        hostile_neighbors = []
        allied_neighbors = []
        enemy_neighbor_cmds = 0

        for nid in c["adjacent"]:
            nb = by_idx.get(nid)
            if not nb:
                continue
            if nb["faction"] == c["faction"]:
                allied_neighbors.append(nid)
            elif nb["faction"] in FACTIONS:
                hostile_neighbors.append(nid)
                enemy_neighbor_cmds += nb["commanders"]

        is_border = len(hostile_neighbors) > 0
        net_extra_cmds = max(0, c["commanders"] - enemy_neighbor_cmds) if is_border else 0
        hourly_rate = round(
            0.5 - (1.0 * len(hostile_neighbors)) + (0.05 * net_extra_cmds), 2
        )

        if c["blood_moon"]:
            status = "Blood Moon"
        elif c["under_attack"]:
            status = "Under Attack"
        elif not is_border:
            status = "Safe Interior"
        elif hourly_rate < 0:
            status = "Bleeding"
        elif hourly_rate > 0:
            status = "Fortifying"
        else:
            status = "Holding"

        max_pwr = faction_max_power.get(c["faction"], 0)
        rel = max(0.0, min(1.0, c["strength_pct"] / 100.0))
        est_enemy_power = int(round(max_pwr * (0.10 + 0.90 * rel))) if max_pwr else 0
        est_required_power = (est_enemy_power * 2) // 3

        c["hostile_neighbors"] = hostile_neighbors
        c["allied_neighbors"] = allied_neighbors
        c["hostile_count"] = len(hostile_neighbors)
        c["enemy_neighbor_commanders"] = enemy_neighbor_cmds
        c["net_extra_commanders"] = net_extra_cmds
        c["hourly_rate_pp"] = hourly_rate
        c["is_border"] = is_border
        c["status"] = status
        c["est_max_power"] = max_pwr
        c["est_enemy_power"] = est_enemy_power
        c["est_required_power"] = est_required_power

    parsed.sort(key=lambda x: x["index"])
    return parsed, detected_fields


def summarize_league(castles: list[dict]) -> dict:
    total_castles = len(castles)
    total_commanders = sum(c["commanders"] for c in castles)

    faction_stats: dict[str, dict] = {}
    for f in FACTIONS:
        fc = [c for c in castles if c["faction"] == f]
        cmd_total = sum(c["commanders"] for c in fc)
        border_fc = [c for c in fc if c["is_border"]]
        interior_fc = [c for c in fc if not c["is_border"]]
        border_cmds = sum(c["commanders"] for c in border_fc)
        interior_cmds = sum(c["commanders"] for c in interior_fc)
        avg_str = round(sum(c["strength_pct"] for c in fc) / len(fc), 1) if fc else 0.0
        types_counter = Counter(c["castle_type"] for c in fc)
        max_pwr = estimate_faction_max_power(len(fc)) if fc else 0
        min_req = min((c["est_required_power"] for c in fc), default=0)

        faction_stats[f] = {
            "castles": len(fc),
            "castle_share_pct": round((len(fc) / total_castles) * 100.0, 1) if total_castles else 0.0,
            "iir_bonus_pct": len(fc),
            "max_castle_power": max_pwr,
            "floor_castle_power": int(round(max_pwr * 0.10)),
            "min_siege_required": min_req,
            "commanders": cmd_total,
            "commander_share_pct": round((cmd_total / total_commanders) * 100.0, 1) if total_commanders else 0.0,
            "border_castles": len(border_fc),
            "interior_castles": len(interior_fc),
            "border_commanders": border_cmds,
            "interior_commanders": interior_cmds,
            "avg_strength_pct": avg_str,
            "blood_moons": sum(1 for c in fc if c["blood_moon"]),
            "under_attack": sum(1 for c in fc if c["under_attack"]),
            "bleeding_castles": sum(1 for c in fc if c["status"] == "Bleeding"),
            "castle_types": dict(sorted(types_counter.items())),
        }

    account_agg: dict[str, dict] = {}
    for c in castles:
        owner = c["owner"]
        if not owner or owner == "Unclaimed":
            continue
        rec = account_agg.setdefault(
            owner,
            {
                "account": owner,
                "faction": c["faction"],
                "castles_held": 0,
                "castle_indexes": [],
                "total_commanders": 0,
                "blood_moon_castles": 0,
                "under_attack_castles": 0,
                "latest_capture": "",
            },
        )
        rec["castles_held"] += 1
        rec["castle_indexes"].append(c["index"])
        rec["total_commanders"] += c["commanders"]
        if c["blood_moon"]:
            rec["blood_moon_castles"] += 1
        if c["under_attack"]:
            rec["under_attack_castles"] += 1
        if c["captured_at"] and c["captured_at"] > rec["latest_capture"]:
            rec["latest_capture"] = c["captured_at"]
            rec["faction"] = c["faction"]

    top_accounts = sorted(
        account_agg.values(),
        key=lambda a: (a["castles_held"], a["total_commanders"], a["account"].lower()),
        reverse=True,
    )

    top_garrisons = sorted(
        castles,
        key=lambda c: (c["commanders"], c["hostile_count"]),
        reverse=True,
    )[:20]

    flashpoints = sorted(
        [c for c in castles if c["blood_moon"] or c["under_attack"] or c["status"] == "Bleeding"],
        key=lambda c: (
            0 if c["blood_moon"] else (1 if c["under_attack"] else 2),
            c["hourly_rate_pp"],
            c["strength_pct"],
        ),
    )[:20]

    return {
        "total_castles": total_castles,
        "total_commanders": total_commanders,
        "unique_owners": len(account_agg),
        "total_blood_moons": sum(1 for c in castles if c["blood_moon"]),
        "total_under_attack": sum(1 for c in castles if c["under_attack"]),
        "factions": faction_stats,
        "top_accounts": top_accounts[:40],
        "top_garrisons": [
            {
                "index": c["index"],
                "name": c["name"],
                "faction": c["faction"],
                "owner": c["owner"],
                "commanders": c["commanders"],
                "strength_pct": c["strength_pct"],
                "est_enemy_power": c["est_enemy_power"],
                "est_required_power": c["est_required_power"],
                "is_border": c["is_border"],
                "hostile_count": c["hostile_count"],
                "hourly_rate_pp": c["hourly_rate_pp"],
                "status": c["status"],
            }
            for c in top_garrisons
        ],
        "flashpoints": [
            {
                "index": c["index"],
                "name": c["name"],
                "faction": c["faction"],
                "owner": c["owner"],
                "castle_type": c["castle_type"],
                "strength_pct": c["strength_pct"],
                "est_enemy_power": c["est_enemy_power"],
                "est_required_power": c["est_required_power"],
                "commanders": c["commanders"],
                "hostile_count": c["hostile_count"],
                "hourly_rate_pp": c["hourly_rate_pp"],
                "blood_moon": c["blood_moon"],
                "under_attack": c["under_attack"],
                "status": c["status"],
            }
            for c in flashpoints
        ],
    }


def update_league_history(
    hist_league: dict,
    league_id: str,
    league_label: str,
    prev_castles: list[dict],
    curr_castles: list[dict],
    timeline_point: dict,
    seed_timeline: list[dict],
    now_dt: datetime.datetime,
    now_iso: str,
) -> tuple[dict, int]:
    if not hist_league:
        hist_league = {
            "id": league_id,
            "label": league_label,
            "tracking_since_utc": seed_timeline[0]["ts"] if seed_timeline else now_iso,
            "last_updated_utc": now_iso,
            "snapshots_recorded": len(seed_timeline),
            "timeline": list(seed_timeline),
            "events": [],
            "castle_stats": {},
            "conqueror_stats": {},
            "active_flags": {},
        }

    timeline = list(hist_league.get("timeline", []))
    bucket = now_iso[:15]
    if timeline and timeline[-1].get("ts", "")[:15] == bucket:
        timeline[-1] = timeline_point
    else:
        timeline.append(timeline_point)
        hist_league["snapshots_recorded"] = int(hist_league.get("snapshots_recorded", 0)) + 1
    hist_league["timeline"] = timeline[-MAX_ARCHIVE_TIMELINE:]

    castle_stats: dict[str, dict] = hist_league.setdefault("castle_stats", {})
    conqueror_stats: dict[str, dict] = hist_league.setdefault("conqueror_stats", {})
    active_flags: dict[str, dict] = hist_league.setdefault("active_flags", {})
    events: list[dict] = list(hist_league.get("events", []))

    prev_map = {c["index"]: c for c in prev_castles}
    new_events: list[dict] = []

    for c in curr_castles:
        idx = c["index"]
        s_idx = str(idx)
        cs = castle_stats.setdefault(
            s_idx,
            {
                "index": idx,
                "castle_type": c["castle_type"],
                "current_faction": c["faction"],
                "current_owner": c["owner"],
                "current_captured_at": c["captured_at"],
                "flips": 0,
                "betrayals": 0,
                "owner_changes": 0,
                "blood_moons": 0,
                "sieges": 0,
                "last_event_ts": "",
            },
        )
        cs["castle_type"] = c["castle_type"]
        cs["current_faction"] = c["faction"]
        cs["current_owner"] = c["owner"]
        cs["current_captured_at"] = c["captured_at"]

        af = active_flags.setdefault(s_idx, {})
        old = prev_map.get(idx)

        if old is None:
            if c["blood_moon"] and not af.get("blood_moon_since"):
                af["blood_moon_since"] = now_iso
            if c["under_attack"] and not af.get("under_attack_since"):
                af["under_attack_since"] = now_iso
            continue

        faction_changed = old.get("faction") != c["faction"]
        owner_changed = old.get("owner") != c["owner"]
        cap_changed = bool(c["captured_at"] and old.get("captured_at") and c["captured_at"] != old.get("captured_at"))

        if faction_changed or owner_changed or cap_changed:
            if faction_changed and not owner_changed and c["owner"] != "Unclaimed":
                ev_type = "betrayal"
                cs["flips"] += 1
                cs["betrayals"] += 1
            elif faction_changed:
                ev_type = "faction_flip"
                cs["flips"] += 1
                cs["owner_changes"] += 1
            else:
                ev_type = "owner_change"
                cs["owner_changes"] += 1

            ev_ts = c["captured_at"] or now_iso
            cs["last_event_ts"] = ev_ts

            new_events.append(
                {
                    "id": f"{now_iso}_{idx}_{ev_type}",
                    "ts": ev_ts,
                    "detected_ts": now_iso,
                    "type": ev_type,
                    "castle_index": idx,
                    "castle_type": c["castle_type"],
                    "from_faction": old.get("faction", "Unclaimed"),
                    "to_faction": c["faction"],
                    "from_owner": old.get("owner", "Unclaimed"),
                    "to_owner": c["owner"],
                    "strength_pct": c["strength_pct"],
                    "commanders": c["commanders"],
                    "blood_moon": c["blood_moon"],
                    "duration_mins": None,
                }
            )

            if ev_type in ("faction_flip", "owner_change") and c["owner"] != "Unclaimed":
                conq = conqueror_stats.setdefault(
                    c["owner"],
                    {
                        "account": c["owner"],
                        "last_faction": c["faction"],
                        "captures": 0,
                        "faction_flips": 0,
                        "castles_taken": [],
                        "last_capture_ts": "",
                    },
                )
                conq["captures"] += 1
                if ev_type == "faction_flip":
                    conq["faction_flips"] += 1
                conq["last_faction"] = c["faction"]
                if idx not in conq["castles_taken"]:
                    conq["castles_taken"].append(idx)
                conq["last_capture_ts"] = ev_ts

        old_bm = bool(old.get("blood_moon"))
        if c["blood_moon"] and not old_bm:
            af["blood_moon_since"] = now_iso
            cs["blood_moons"] += 1
            cs["last_event_ts"] = now_iso
            new_events.append(
                {
                    "id": f"{now_iso}_{idx}_bm_start",
                    "ts": now_iso,
                    "detected_ts": now_iso,
                    "type": "blood_moon_start",
                    "castle_index": idx,
                    "castle_type": c["castle_type"],
                    "from_faction": c["faction"],
                    "to_faction": c["faction"],
                    "from_owner": c["owner"],
                    "to_owner": c["owner"],
                    "strength_pct": c["strength_pct"],
                    "commanders": c["commanders"],
                    "blood_moon": True,
                    "duration_mins": None,
                }
            )
        elif not c["blood_moon"] and old_bm:
            dur = mins_between(af.pop("blood_moon_since", ""), now_dt)
            new_events.append(
                {
                    "id": f"{now_iso}_{idx}_bm_end",
                    "ts": now_iso,
                    "detected_ts": now_iso,
                    "type": "blood_moon_end",
                    "castle_index": idx,
                    "castle_type": c["castle_type"],
                    "from_faction": c["faction"],
                    "to_faction": c["faction"],
                    "from_owner": c["owner"],
                    "to_owner": c["owner"],
                    "strength_pct": c["strength_pct"],
                    "commanders": c["commanders"],
                    "blood_moon": False,
                    "duration_mins": dur,
                }
            )

        old_ua = bool(old.get("under_attack"))
        if c["under_attack"] and not old_ua:
            af["under_attack_since"] = now_iso
            cs["sieges"] += 1
            cs["last_event_ts"] = now_iso
            new_events.append(
                {
                    "id": f"{now_iso}_{idx}_ua_start",
                    "ts": now_iso,
                    "detected_ts": now_iso,
                    "type": "attack_start",
                    "castle_index": idx,
                    "castle_type": c["castle_type"],
                    "from_faction": c["faction"],
                    "to_faction": c["faction"],
                    "from_owner": c["owner"],
                    "to_owner": c["owner"],
                    "strength_pct": c["strength_pct"],
                    "commanders": c["commanders"],
                    "blood_moon": c["blood_moon"],
                    "duration_mins": None,
                }
            )
        elif not c["under_attack"] and old_ua:
            dur = mins_between(af.pop("under_attack_since", ""), now_dt)
            new_events.append(
                {
                    "id": f"{now_iso}_{idx}_ua_end",
                    "ts": now_iso,
                    "detected_ts": now_iso,
                    "type": "attack_end",
                    "castle_index": idx,
                    "castle_type": c["castle_type"],
                    "from_faction": c["faction"],
                    "to_faction": c["faction"],
                    "from_owner": c["owner"],
                    "to_owner": c["owner"],
                    "strength_pct": c["strength_pct"],
                    "commanders": c["commanders"],
                    "blood_moon": c["blood_moon"],
                    "duration_mins": dur,
                }
            )

        if not c["blood_moon"]:
            af.pop("blood_moon_since", None)
        if not c["under_attack"]:
            af.pop("under_attack_since", None)
        if not af:
            active_flags.pop(s_idx, None)

    if new_events:
        events = new_events + events
        hist_league["events"] = events[:MAX_ARCHIVE_EVENTS]

    hist_league["last_updated_utc"] = now_iso
    return hist_league, len(new_events)


def main() -> None:
    existing_live = load_json_file(DATA_FILE, {"leagues": {}})
    existing_leagues = existing_live.get("leagues", {})

    existing_history = load_json_file(HISTORY_FILE, {"leagues": {}})
    history_leagues = existing_history.get("leagues", {})

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    label_utc = now_utc.strftime("%b %d %H:%M")

    output_leagues: dict[str, dict] = {}
    output_history_leagues: dict[str, dict] = {}
    status_parts: list[str] = []

    for lg in LEAGUES:
        lid = lg["id"]
        encoded = urllib.parse.quote(lid, safe="")
        url = f"https://web.poecdn.com/api/endgame-castles/{encoded}"
        code, payload = http_get_json(url)

        if code != 200 or payload is None:
            status_parts.append(f"{lg['label']}: HTTP {code}")
            if lid in existing_leagues:
                output_leagues[lid] = existing_leagues[lid]
            if lid in history_leagues:
                output_history_leagues[lid] = history_leagues[lid]
            continue

        castles, detected_fields = normalize_castles(payload)
        if not castles:
            status_parts.append(f"{lg['label']}: 0 castles")
            if lid in history_leagues:
                output_history_leagues[lid] = history_leagues[lid]
            continue

        ggg_last_update = extract_ggg_last_update(payload)
        summary = summarize_league(castles)
        prev_league = existing_leagues.get(lid, {})
        prev_castles = prev_league.get("castles", [])
        prev_live_history = prev_league.get("history", [])

        point = {
            "ts": now_iso,
            "label": label_utc,
            "Ezomyte": summary["factions"]["Ezomyte"]["castles"],
            "Maraketh": summary["factions"]["Maraketh"]["castles"],
            "Karui": summary["factions"]["Karui"]["castles"],
            "cmd_Ezomyte": summary["factions"]["Ezomyte"]["commanders"],
            "cmd_Maraketh": summary["factions"]["Maraketh"]["commanders"],
            "cmd_Karui": summary["factions"]["Karui"]["commanders"],
            "blood_moons": summary["total_blood_moons"],
            "under_attack": summary["total_under_attack"],
        }

        live_hist = list(prev_live_history)
        if live_hist and live_hist[-1].get("ts", "")[:15] == now_iso[:15]:
            live_hist[-1] = point
        else:
            live_hist.append(point)
        live_hist = live_hist[-MAX_LIVE_HISTORY_POINTS:]

        updated_hist, ev_count = update_league_history(
            hist_league=history_leagues.get(lid, {}),
            league_id=lid,
            league_label=lg["label"],
            prev_castles=prev_castles,
            curr_castles=castles,
            timeline_point=point,
            seed_timeline=prev_live_history,
            now_dt=now_utc,
            now_iso=now_iso,
        )
        output_history_leagues[lid] = updated_hist

        edge_count = sum(len(c["adjacent"]) for c in castles) // 2
        coord_count = sum(1 for c in castles if c["block_x"] is not None and c["block_y"] is not None)

        output_leagues[lid] = {
            "id": lid,
            "label": lg["label"],
            "source_url": url,
            "updated_utc": now_iso,
            "ggg_last_update_utc": ggg_last_update,
            "detected_fields": detected_fields,
            "summary": summary,
            "history": live_hist,
            "castles": castles,
        }
        status_parts.append(
            f"{lg['label']}: {summary['total_castles']} castles, {coord_count} coords, {edge_count} links, +{ev_count} events"
        )

    default_league = (
        "Conquerors of Wraeclast"
        if "Conquerors of Wraeclast" in output_leagues
        else next(iter(output_leagues.keys()), "Conquerors of Wraeclast")
    )

    live_result = {
        "meta": {
            "title": "PoE 2 1.0 Live Castle War Telemetry",
            "last_updated_utc": now_iso,
            "next_update_note": "Auto-synced hourly from GGG Endgame Castles API",
            "default_league": default_league,
            "status": " | ".join(status_parts),
        },
        "leagues": output_leagues,
    }

    history_result = {
        "meta": {
            "title": "PoE 2 1.0 Castle War Historical Archive",
            "last_updated_utc": now_iso,
            "default_league": default_league,
            "status": " | ".join(status_parts),
        },
        "leagues": output_history_leagues,
    }

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(live_result, f, indent=2, ensure_ascii=False)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history_result, f, indent=2, ensure_ascii=False)

    print("Castle sync + history archive complete:", live_result["meta"]["status"])


if __name__ == "__main__":
    main()
