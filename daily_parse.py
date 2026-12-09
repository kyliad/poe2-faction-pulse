import datetime
import html
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data.json"
USER_AGENT = "PoE2-Faction-War-Pulse/2.0 (github-pages-daily-tracker)"

FACTION_KEYWORDS = {
    "Ezomyte": ["ezomyte", "ezomites", "e-block", "eblock", "river keep"],
    "Maraketh": ["maraketh", "desert rampart", "asala", "balbala"],
    "Karui": ["karui", "island stronghold", "tavakai"],
}
GENERAL_WAR_TERMS = ["faction", "castle", "sanguar", "stronghold", "siege", "conquerors"]


def http_get(url: str, timeout: int = 12, extra_headers: dict | None = None) -> tuple[int, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.getcode(), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def parse_human_count(raw: str) -> int:
    """Convert strings like '564,618', '425K subscribers', or '1.24M' into integers."""
    if not raw:
        return 0
    cleaned = raw.replace(",", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*([KMBkmb])?", cleaned)
    if not m:
        return 0
    num = float(m.group(1))
    suffix = (m.group(2) or "").upper()
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(suffix, 1)
    return int(round(num * mult))


def detect_faction_tag(text: str) -> str:
    low = text.lower()
    hits = {f: sum(1 for kw in kws if kw in low) for f, kws in FACTION_KEYWORDS.items()}
    nonzero = sorted([(f, c) for f, c in hits.items() if c > 0], key=lambda x: x[1], reverse=True)
    if not nonzero:
        return "All"
    if len(nonzero) > 1 and nonzero[0][1] == nonzero[1][1]:
        return "All"
    return nonzero[0][0]


def is_faction_related(text: str) -> bool:
    low = text.lower()
    for kws in FACTION_KEYWORDS.values():
        if any(kw in low for kw in kws):
            return True
    return any(term in low for term in GENERAL_WAR_TERMS)


def format_short_num(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


# ---------------------------------------------------------------------------
# 1. Twitch Streamer Parser (Helix API if configured, else Zero-Key DecAPI)
# ---------------------------------------------------------------------------
def _get_twitch_app_token(client_id: str, client_secret: str) -> str:
    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://id.twitch.tv/oauth2/token",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8")).get("access_token", "")
    except Exception:
        return ""


def fetch_twitch_creators(creators: list[dict]) -> tuple[list[dict], str]:
    signals: list[dict] = []
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    client_id = os.environ.get("TWITCH_CLIENT_ID", "").strip()
    client_secret = os.environ.get("TWITCH_CLIENT_SECRET", "").strip()

    # Path A: Official Twitch Helix API (fastest & most accurate if secrets are set)
    if client_id and client_secret:
        token = _get_twitch_app_token(client_id, client_secret)
        if token:
            headers = {"Client-Id": client_id, "Authorization": f"Bearer {token}"}
            handle_map = {
                c["twitch_handle"].strip().lower(): c
                for c in creators
                if (c.get("twitch_handle") or "").strip()
            }
            handles = list(handle_map.keys())
            id_to_handle: dict[str, str] = {}

            # Batch lookup user IDs
            for i in range(0, len(handles), 50):
                batch = handles[i : i + 50]
                qs = "&".join(f"login={urllib.parse.quote(h)}" for h in batch)
                st, raw = http_get(f"https://api.twitch.tv/helix/users?{qs}", extra_headers=headers)
                if st == 200 and raw:
                    for u in json.loads(raw).get("data", []):
                        id_to_handle[u["id"]] = u["login"].lower()

            # Fetch channel titles/games in batches
            ids = list(id_to_handle.keys())
            for i in range(0, len(ids), 50):
                batch_ids = ids[i : i + 50]
                qs = "&".join(f"broadcaster_id={bid}" for bid in batch_ids)
                st, raw = http_get(f"https://api.twitch.tv/helix/channels?{qs}", extra_headers=headers)
                if st == 200 and raw:
                    for ch in json.loads(raw).get("data", []):
                        h = id_to_handle.get(ch["broadcaster_id"])
                        if h and h in handle_map:
                            c = handle_map[h]
                            c["last_twitch_title"] = ch.get("title", "")[:140]
                            c["last_twitch_game"] = ch.get("game_name", "")

            # Fetch exact follower counts per channel
            updated_cnt = 0
            for bid, h in id_to_handle.items():
                st, raw = http_get(
                    f"https://api.twitch.tv/helix/channels/followers?broadcaster_id={bid}&first=1",
                    extra_headers=headers,
                )
                if st == 200 and raw:
                    total = int(json.loads(raw).get("total", 0))
                    if total > 0:
                        handle_map[h]["twitch_followers"] = total
                        updated_cnt += 1

            for h, c in handle_map.items():
                title = c.get("last_twitch_title", "")
                if title and is_faction_related(title):
                    tag = detect_faction_tag(title)
                    if tag == "All" and c.get("faction") in FACTION_KEYWORDS:
                        tag = c["faction"]
                    signals.append(
                        {
                            "source": "Twitch",
                            "faction": tag,
                            "title": f"{c['name']}: {title[:115]}",
                            "url": f"https://www.twitch.tv/{h}",
                            "score_label": f"{format_short_num(c.get('twitch_followers', 0))} flw",
                            "rank_score": 160,
                            "date": today,
                        }
                    )
            return signals[:6], f"Twitch Helix ok ({updated_cnt} channels)"

    # Path B: Zero-Key Public DecAPI Fallback
    checked = 0
    updated_followers = 0
    for c in creators:
        handle = (c.get("twitch_handle") or "").strip().lower()
        if not handle:
            continue
        checked += 1

        # 1) Follower count
        st_f, txt_f = http_get(f"https://decapi.me/twitch/followcount/{urllib.parse.quote(handle)}", timeout=8)
        if st_f == 200 and txt_f and "error" not in txt_f.lower() and "not found" not in txt_f.lower():
            val = parse_human_count(txt_f)
            if val > 0:
                c["twitch_followers"] = val
                updated_followers += 1

        # 2) Latest stream title & game
        st_t, txt_t = http_get(f"https://decapi.me/twitch/title/{urllib.parse.quote(handle)}", timeout=8)
        if st_t == 200 and txt_t and "error" not in txt_t.lower() and "not found" not in txt_t.lower():
            title = txt_t.strip()[:140]
            c["last_twitch_title"] = title
            if is_faction_related(title):
                tag = detect_faction_tag(title)
                if tag == "All" and c.get("faction") in FACTION_KEYWORDS:
                    tag = c["faction"]
                signals.append(
                    {
                        "source": "Twitch",
                        "faction": tag,
                        "title": f"{c['name']}: {title[:115]}",
                        "url": f"https://www.twitch.tv/{handle}",
                        "score_label": f"{format_short_num(c.get('twitch_followers', 0))} flw",
                        "rank_score": 160,
                        "date": today,
                    }
                )

        st_g, txt_g = http_get(f"https://decapi.me/twitch/game/{urllib.parse.quote(handle)}", timeout=8)
        if st_g == 200 and txt_g and "error" not in txt_g.lower() and "not found" not in txt_g.lower():
            c["last_twitch_game"] = txt_g.strip()[:80]

        time.sleep(0.12)

    return signals[:6], f"Twitch parsed {checked} channels ({updated_followers} follower counts refreshed)"


# ---------------------------------------------------------------------------
# 2. YouTube Creator RSS & Subscriber Count Parser
# ---------------------------------------------------------------------------
def inspect_youtube_channel(handle: str) -> tuple[str, int]:
    """Extract UC... channel ID and subscriber count from a public YouTube @handle page."""
    clean = handle.strip().lstrip("@")
    if not clean:
        return "", 0
    status, body = http_get(f"https://www.youtube.com/@{urllib.parse.quote(clean)}", timeout=10)
    if status != 200 or not body:
        return "", 0

    cid = ""
    for pat in (
        r'<meta itemprop="identifier" content="(UC[a-zA-Z0-9_-]{22})"',
        r'"externalId":"(UC[a-zA-Z0-9_-]{22})"',
        r'"channelId":"(UC[a-zA-Z0-9_-]{22})"',
    ):
        m = re.search(pat, body)
        if m:
            cid = m.group(1)
            break

    subs = 0
    for pat in (
        r'"subscriberCountText":\{"simpleText":"([^"]+)"',
        r'"content":"([0-9.,]+\s*[KMB]?\s+subscribers)"',
        r'([0-9.,]+\s*[KMB]?)\s+subscribers',
    ):
        m = re.search(pat, body, re.IGNORECASE)
        if m:
            parsed = parse_human_count(m.group(1))
            if parsed > 0:
                subs = parsed
                break

    return cid, subs


def fetch_youtube_creators(creators: list[dict]) -> tuple[list[dict], str]:
    yt_signals: list[dict] = []
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=5)
    # Refresh up to 14 missing channel IDs / subscriber counts per daily run
    inspect_budget = 14
    checked_feeds = 0
    refreshed_subs = 0

    # Prioritize creators missing channel_id or subscriber counts
    ordered = sorted(
        creators,
        key=lambda c: (
            0 if not c.get("youtube_channel_id") else 1,
            0 if not c.get("youtube_subscribers") else 1,
        ),
    )

    for c in ordered:
        handle = (c.get("youtube_handle") or "").strip()
        cid = (c.get("youtube_channel_id") or "").strip()
        subs = int(c.get("youtube_subscribers") or 0)

        if handle and (not cid or subs == 0) and inspect_budget > 0:
            found_cid, found_subs = inspect_youtube_channel(handle)
            inspect_budget -= 1
            if found_cid:
                c["youtube_channel_id"] = found_cid
                cid = found_cid
            if found_subs > 0:
                c["youtube_subscribers"] = found_subs
                refreshed_subs += 1

        if not cid:
            continue

        status, xml_body = http_get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=8)
        if status != 200 or not xml_body:
            continue
        checked_feeds += 1

        try:
            root = ET.fromstring(xml_body)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns)[:5]:
                title_el = entry.find("atom:title", ns)
                link_el = entry.find("atom:link", ns)
                pub_el = entry.find("atom:published", ns)

                title = title_el.text.strip() if title_el is not None and title_el.text else ""
                href = link_el.attrib.get("href", "") if link_el is not None else ""
                pub_str = pub_el.text.strip() if pub_el is not None and pub_el.text else ""

                if not title or not is_faction_related(title):
                    continue
                if pub_str:
                    try:
                        dt = datetime.datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                        if dt < cutoff:
                            continue
                    except Exception:
                        pass

                tag = detect_faction_tag(title)
                if tag == "All" and c.get("faction") in FACTION_KEYWORDS:
                    tag = c["faction"]

                yt_signals.append(
                    {
                        "source": "YouTube",
                        "faction": tag,
                        "title": f"{c['name']}: {title[:115]}",
                        "url": href,
                        "score_label": "New Video",
                        "rank_score": 150,
                        "date": pub_str[:10] if len(pub_str) >= 10 else datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
                    }
                )
        except Exception:
            continue

    return yt_signals[:6], f"YouTube checked {checked_feeds} feeds ({refreshed_subs} sub counts updated)"


# ---------------------------------------------------------------------------
# 3. Reddit r/PathOfExile2 Daily Pulse (JSON with RSS Fallback)
# ---------------------------------------------------------------------------
def fetch_reddit_signals() -> tuple[list[dict], dict[str, float], str]:
    signals: list[dict] = []
    scores = {"Ezomyte": 0.0, "Maraketh": 0.0, "Karui": 0.0}
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    json_urls = [
        "https://www.reddit.com/r/PathOfExile2/search.json?q=ezomyte+OR+maraketh+OR+karui+OR+faction&restrict_sr=1&sort=top&t=week&limit=25",
        "https://www.reddit.com/r/PathOfExile2/hot.json?limit=35",
    ]
    seen_urls = set()
    got_json = False

    for url in json_urls:
        status, body = http_get(url)
        if status != 200 or not body:
            continue
        try:
            children = json.loads(body).get("data", {}).get("children", [])
            got_json = True
        except Exception:
            continue

        for child in children:
            post = child.get("data", {})
            title = html.unescape(post.get("title", "")).strip()
            selftext = post.get("selftext", "")[:400]
            permalink = post.get("permalink", "")
            full_url = f"https://www.reddit.com{permalink}" if permalink else ""
            upvotes = int(post.get("ups", 0))
            comments = int(post.get("num_comments", 0))

            if not title or full_url in seen_urls:
                continue
            combined = f"{title} {selftext}"
            if not is_faction_related(combined):
                continue

            seen_urls.add(full_url)
            tag = detect_faction_tag(combined)
            if tag in scores:
                scores[tag] += max(1.0, (upvotes ** 0.5) + (comments * 0.2))

            signals.append(
                {
                    "source": "Reddit",
                    "faction": tag,
                    "title": title[:140],
                    "url": full_url,
                    "score_label": f"{upvotes}↑ • {comments}💬",
                    "rank_score": upvotes + comments * 2,
                    "date": today,
                }
            )

    if got_json:
        signals.sort(key=lambda x: x.get("rank_score", 0), reverse=True)
        return signals[:6], scores, f"Reddit JSON ok ({len(signals)} posts)"

    # RSS Fallback
    rss_url = "https://www.reddit.com/r/PathOfExile2/search.rss?q=ezomyte+OR+maraketh+OR+karui+OR+faction&restrict_sr=1&sort=new"
    status, body = http_get(rss_url)
    if status == 200 and body:
        try:
            root = ET.fromstring(body)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns)[:20]:
                title_el = entry.find("atom:title", ns)
                link_el = entry.find("atom:link", ns)
                title = html.unescape(title_el.text).strip() if title_el is not None and title_el.text else ""
                href = link_el.attrib.get("href", "") if link_el is not None else ""
                if not title or not is_faction_related(title):
                    continue
                tag = detect_faction_tag(title)
                if tag in scores:
                    scores[tag] += 5.0
                signals.append(
                    {
                        "source": "Reddit",
                        "faction": tag,
                        "title": title[:140],
                        "url": href,
                        "score_label": "RSS Post",
                        "rank_score": 10,
                        "date": today,
                    }
                )
            return signals[:6], scores, f"Reddit RSS fallback ok ({len(signals)} posts)"
        except Exception:
            pass

    return [], scores, "Reddit temporarily unreachable"


# ---------------------------------------------------------------------------
# 4. GGG 1.0 Public API Telemetry Probe
# ---------------------------------------------------------------------------
def probe_ggg_apis() -> dict:
    targets = [
        ("GGG PoE 2 Leagues API", "https://api.pathofexile.com/league?realm=poe2"),
        ("GGG PoE 2 Currency CDN", "https://web.poecdn.com/api/currency-exchange/poe2/"),
        ("poe.ninja PoE 2 Leagues", "https://poe.ninja/poe2/api/economy/leagues"),
    ]
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    endpoints = []
    any_detected = False

    for name, url in targets:
        status, body = http_get(url, timeout=10)
        detected = any(k in body.lower() for k in ("ezomyte", "maraketh", "karui", "sanguar", "castle"))
        if detected:
            any_detected = True
        endpoints.append({"name": name, "status": status, "faction_keys_detected": detected})

    return {
        "last_checked_utc": now_iso,
        "official_faction_feed_detected": any_detected,
        "endpoints": endpoints,
    }


# ---------------------------------------------------------------------------
# 5. Audience Reach + Blended Global Distribution Math
# ---------------------------------------------------------------------------
def _to_pct_map(totals: dict[str, int]) -> dict[str, int]:
    grand = sum(totals.values())
    if grand <= 0:
        return {"Ezomyte": 0, "Maraketh": 0, "Karui": 0}
    ez = round((totals["Ezomyte"] / grand) * 100)
    mk = round((totals["Maraketh"] / grand) * 100)
    ka = max(0, 100 - ez - mk)
    return {"Ezomyte": ez, "Maraketh": mk, "Karui": ka}


def compute_reach_and_distribution(
    creators: list[dict], reddit_scores: dict[str, float], prev_dist: dict
) -> tuple[dict, dict[str, int]]:
    tw_totals = {"Ezomyte": 0, "Maraketh": 0, "Karui": 0}
    yt_totals = {"Ezomyte": 0, "Maraketh": 0, "Karui": 0}
    comb_totals = {"Ezomyte": 0, "Maraketh": 0, "Karui": 0}
    log_weights = {"Ezomyte": 0.0, "Maraketh": 0.0, "Karui": 0.0}

    for c in creators:
        f = c.get("faction")
        tw = int(c.get("twitch_followers") or 0)
        yt = int(c.get("youtube_subscribers") or 0)
        tot = tw + yt
        if f in comb_totals:
            tw_totals[f] += tw
            yt_totals[f] += yt
            comb_totals[f] += tot
            # Log-dampened creator presence weight so larger creators carry stronger pull
            # without letting a single mega-outlier erase smaller PoE-native communities.
            log_weights[f] += math.log10(tot + 5_000)

    reach_dist = {
        "combined": {"totals": comb_totals, "percentages": _to_pct_map(comb_totals)},
        "twitch": {"totals": tw_totals, "percentages": _to_pct_map(tw_totals)},
        "youtube": {"totals": yt_totals, "percentages": _to_pct_map(yt_totals)},
    }

    # Blended Global Player Distribution:
    # 50% F2P casual baseline + 30% presence-weighted creator gravity + 20% daily Reddit pulse
    casual_base = {"Ezomyte": 52.0, "Maraketh": 30.0, "Karui": 18.0}
    sum_w = sum(log_weights.values()) or 1.0
    creator_pct = {k: (log_weights[k] / sum_w) * 100.0 for k in ("Ezomyte", "Maraketh", "Karui")}

    total_r = sum(reddit_scores.values())
    if total_r >= 10.0:
        reddit_pct = {k: (reddit_scores[k] / total_r) * 100.0 for k in ("Ezomyte", "Maraketh", "Karui")}
    else:
        reddit_pct = {k: float(prev_dist.get(k, 33)) for k in ("Ezomyte", "Maraketh", "Karui")}

    blended = {
        k: 0.50 * casual_base[k] + 0.30 * creator_pct[k] + 0.20 * reddit_pct[k]
        for k in ("Ezomyte", "Maraketh", "Karui")
    }
    ez = round(blended["Ezomyte"])
    mk = round(blended["Maraketh"])
    ka = max(0, 100 - ez - mk)
    return reach_dist, {"Ezomyte": ez, "Maraketh": mk, "Karui": ka}


# ---------------------------------------------------------------------------
# 6. Optional Discord Morning Briefing
# ---------------------------------------------------------------------------
def post_discord_briefing(data: dict) -> str:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url.startswith("https://discord"):
        return "Discord skipped (no secret configured)"

    dist = data["distribution"]
    delta = data["delta_24h"]
    reach = data["reach_distribution"]["combined"]

    def fmt_d(v: int) -> str:
        return f"+{v}%" if v > 0 else f"{v}%"

    embed = {
        "title": "⚔️ PoE 2 Faction War — Daily Pulse Briefing",
        "description": f"Automated daily parse for **{data['meta']['league']}**",
        "color": 0xE2B857,
        "fields": [
            {
                "name": "Projected Global Split (24h Delta)",
                "value": (
                    f"🛡️ **Ezomyte:** `{dist['Ezomyte']}%` ({fmt_d(delta['Ezomyte'])})\n"
                    f"🔥 **Maraketh:** `{dist['Maraketh']}%` ({fmt_d(delta['Maraketh'])})\n"
                    f"🌊 **Karui:** `{dist['Karui']}%` ({fmt_d(delta['Karui'])})"
                ),
                "inline": True,
            },
            {
                "name": "Creator Audience Reach (Twitch + YT)",
                "value": (
                    f"🛡️ **Ezomyte:** `{reach['percentages']['Ezomyte']}%` ({format_short_num(reach['totals']['Ezomyte'])})\n"
                    f"🔥 **Maraketh:** `{reach['percentages']['Maraketh']}%` ({format_short_num(reach['totals']['Maraketh'])})\n"
                    f"🌊 **Karui:** `{reach['percentages']['Karui']}%` ({format_short_num(reach['totals']['Karui'])})"
                ),
                "inline": True,
            },
        ],
        "footer": {"text": data["meta"]["last_parse_status"][:180]},
    }

    payload = json.dumps({"username": "PoE 2 Faction Pulse", "embeds": [embed]}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return f"Discord posted (HTTP {resp.getcode()})"
    except Exception as exc:
        return f"Discord error: {exc}"


def main() -> None:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    prev_dist = dict(data.get("distribution", {"Ezomyte": 48, "Maraketh": 33, "Karui": 19}))
    creators = data.get("creators", [])

    tw_signals, tw_msg = fetch_twitch_creators(creators)
    yt_signals, yt_msg = fetch_youtube_creators(creators)
    rd_signals, rd_scores, rd_msg = fetch_reddit_signals()
    api_probe = probe_ggg_apis()

    reach_dist, new_dist = compute_reach_and_distribution(creators, rd_scores, prev_dist)

    # Sort creators by combined audience reach descending so biggest creators lead each column
    creators.sort(
        key=lambda c: int(c.get("twitch_followers") or 0) + int(c.get("youtube_subscribers") or 0),
        reverse=True,
    )

    merged = tw_signals + yt_signals + rd_signals
    if merged:
        seen = set()
        deduped = []
        for s in merged:
            if s["url"] not in seen:
                seen.add(s["url"])
                deduped.append({k: v for k, v in s.items() if k != "rank_score"})
        data["signals"] = deduped[:10]

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")
    today_label = now_utc.strftime("%b %d")

    history = data.get("history", [])
    if history and history[-1].get("date") == today_str:
        baseline = history[-2] if len(history) >= 2 else prev_dist
        history[-1] = {"date": today_str, "label": today_label, **new_dist}
    else:
        baseline = history[-1] if history else prev_dist
        history.append({"date": today_str, "label": today_label, **new_dist})

    data["history"] = history[-14:]
    data["distribution"] = new_dist
    data["reach_distribution"] = reach_dist
    data["delta_24h"] = {
        k: int(new_dist[k] - int(baseline.get(k, new_dist[k])))
        for k in ("Ezomyte", "Maraketh", "Karui")
    }
    data["api_probe"] = api_probe
    data["meta"]["last_updated_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    data["meta"]["last_parse_status"] = f"{tw_msg} | {yt_msg} | {rd_msg}"

    discord_msg = post_discord_briefing(data)
    print(f"Parse complete: {data['meta']['last_parse_status']} | {discord_msg}")

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
