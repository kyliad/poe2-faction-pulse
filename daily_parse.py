import datetime
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data.json"
USER_AGENT = "PoE2-Faction-War-Pulse/1.0 (github-pages-daily-tracker)"

FACTION_KEYWORDS = {
    "Ezomyte": ["ezomyte", "ezomites", "e-block", "eblock", "river keep"],
    "Maraketh": ["maraketh", "desert rampart", "asala", "balbala"],
    "Karui": ["karui", "island stronghold", "tavakai"],
}
GENERAL_WAR_TERMS = ["faction", "castle", "sanguar", "stronghold", "war", "siege", "conquerors"]


def http_get(url: str, timeout: int = 12) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.getcode(), raw
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def detect_faction_tag(text: str) -> str:
    low = text.lower()
    hits = {
        faction: sum(1 for kw in kws if kw in low)
        for faction, kws in FACTION_KEYWORDS.items()
    }
    nonzero = [(f, c) for f, c in hits.items() if c > 0]
    if not nonzero:
        return "All"
    nonzero.sort(key=lambda x: x[1], reverse=True)
    if len(nonzero) > 1 and nonzero[0][1] == nonzero[1][1]:
        return "All"
    return nonzero[0][0]


def is_faction_related(text: str) -> bool:
    low = text.lower()
    for kws in FACTION_KEYWORDS.values():
        if any(kw in low for kw in kws):
            return True
    return any(term in low for term in GENERAL_WAR_TERMS)


# ---------------------------------------------------------------------------
# 1. Reddit r/PathOfExile2 Daily Pulse (JSON with RSS Fallback)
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
            payload = json.loads(body)
            children = payload.get("data", {}).get("children", [])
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
            weight = max(1.0, (upvotes ** 0.5) + (comments * 0.2))
            if tag in scores:
                scores[tag] += weight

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
        return signals[:8], scores, f"Reddit JSON ok ({len(signals)} posts)"

    # Fallback to Reddit Atom RSS if cloud IP gets 403/429 on JSON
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
            return signals[:8], scores, f"Reddit RSS fallback ok ({len(signals)} posts)"
        except Exception:
            pass

    return [], scores, "Reddit temporarily unreachable (kept prior signals)"


# ---------------------------------------------------------------------------
# 2. YouTube Creator RSS Scanner (Auto-Resolves Channel IDs Gently)
# ---------------------------------------------------------------------------
def resolve_youtube_channel_id(handle: str) -> str:
    clean = handle.strip().lstrip("@")
    if not clean:
        return ""
    status, body = http_get(f"https://www.youtube.com/@{urllib.parse.quote(clean)}", timeout=10)
    if status != 200 or not body:
        return ""
    patterns = [
        r'<meta itemprop="identifier" content="(UC[a-zA-Z0-9_-]{22})"',
        r'"externalId":"(UC[a-zA-Z0-9_-]{22})"',
        r'"channelId":"(UC[a-zA-Z0-9_-]{22})"',
    ]
    for pat in patterns:
        match = re.search(pat, body)
        if match:
            return match.group(1)
    return ""


def fetch_youtube_creator_signals(creators: list[dict]) -> tuple[list[dict], str]:
    yt_signals: list[dict] = []
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=5)
    resolved_budget = 8  # Resolve up to 8 missing channel IDs per daily run to stay fast
    checked_feeds = 0

    for c in creators:
        cid = (c.get("youtube_channel_id") or "").strip()
        handle = (c.get("youtube_handle") or "").strip()
        if not cid and handle and resolved_budget > 0:
            cid = resolve_youtube_channel_id(handle)
            resolved_budget -= 1
            if cid:
                c["youtube_channel_id"] = cid

        if not cid:
            continue

        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        status, xml_body = http_get(feed_url, timeout=8)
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

                pub_date = pub_str[:10] if len(pub_str) >= 10 else ""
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
                        "date": pub_date or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
                    }
                )
        except Exception:
            continue

    return yt_signals[:6], f"YouTube RSS checked {checked_feeds} channels ({len(yt_signals)} war videos)"


# ---------------------------------------------------------------------------
# 3. GGG 1.0 Public API & CDN Telemetry Probe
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
        low = body.lower()
        detected = any(k in low for k in ("ezomyte", "maraketh", "karui", "sanguar", "castle"))
        if detected:
            any_detected = True
        endpoints.append(
            {
                "name": name,
                "status": status,
                "faction_keys_detected": detected,
            }
        )

    return {
        "last_checked_utc": now_iso,
        "official_faction_feed_detected": any_detected,
        "endpoints": endpoints,
    }


# ---------------------------------------------------------------------------
# 4. Blended Distribution Model
# ---------------------------------------------------------------------------
def compute_distribution(creators: list[dict], reddit_scores: dict[str, float], prev_dist: dict) -> dict[str, int]:
    # 1) F2P casual baseline (50% weight) — center UI + Knight/European castle bias
    casual_base = {"Ezomyte": 52.0, "Maraketh": 30.0, "Karui": 18.0}

    # 2) Creator coalition share (30% weight)
    c_counts = {"Ezomyte": 0, "Maraketh": 0, "Karui": 0}
    for c in creators:
        f = c.get("faction")
        if f in c_counts:
            c_counts[f] += 1
    total_creators = sum(c_counts.values()) or 1
    creator_pct = {k: (v / total_creators) * 100.0 for k, v in c_counts.items()}

    # 3) Daily community pulse from Reddit (20% weight; falls back to prior split if no hits)
    total_r = sum(reddit_scores.values())
    if total_r >= 10.0:
        reddit_pct = {k: (v / total_r) * 100.0 for k, v in reddit_scores.items()}
    else:
        reddit_pct = {
            "Ezomyte": float(prev_dist.get("Ezomyte", 48)),
            "Maraketh": float(prev_dist.get("Maraketh", 33)),
            "Karui": float(prev_dist.get("Karui", 19)),
        }

    blended = {
        k: 0.50 * casual_base[k] + 0.30 * creator_pct[k] + 0.20 * reddit_pct[k]
        for k in ("Ezomyte", "Maraketh", "Karui")
    }
    ez = round(blended["Ezomyte"])
    mk = round(blended["Maraketh"])
    ka = max(0, 100 - ez - mk)
    return {"Ezomyte": ez, "Maraketh": mk, "Karui": ka}


# ---------------------------------------------------------------------------
# 5. Optional Discord Morning Briefing Webhook
# ---------------------------------------------------------------------------
def post_discord_briefing(data: dict) -> str:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url.startswith("https://discord"):
        return "Discord skipped (no secret configured)"

    dist = data["distribution"]
    delta = data["delta_24h"]

    def fmt_d(val: int) -> str:
        return f"+{val}%" if val > 0 else f"{val}%"

    top_signals = data.get("signals", [])[:4]
    sig_lines = [
        f"• `[{s['source']} • {s['faction']}]` [{s['title'][:80]}]({s['url']})"
        for s in top_signals
    ]

    embed = {
        "title": "⚔️ PoE 2 Faction War — Daily Pulse Briefing",
        "description": f"Automated daily parse for **{data['meta']['league']}**",
        "color": 0xE2B857,
        "fields": [
            {
                "name": "Current Faction Split (24h Delta)",
                "value": (
                    f"🛡️ **Ezomyte:** `{dist['Ezomyte']}%` ({fmt_d(delta['Ezomyte'])})\n"
                    f"🔥 **Maraketh:** `{dist['Maraketh']}%` ({fmt_d(delta['Maraketh'])})\n"
                    f"🌊 **Karui:** `{dist['Karui']}%` ({fmt_d(delta['Karui'])})"
                ),
                "inline": False,
            },
            {
                "name": "Top Daily Signals",
                "value": "\n".join(sig_lines) if sig_lines else "No new high-volume signals detected today.",
                "inline": False,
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


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------
def main() -> None:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    prev_dist = dict(data.get("distribution", {"Ezomyte": 48, "Maraketh": 33, "Karui": 19}))
    creators = data.get("creators", [])

    reddit_signals, reddit_scores, reddit_msg = fetch_reddit_signals()
    yt_signals, yt_msg = fetch_youtube_creator_signals(creators)
    api_probe = probe_ggg_apis()

    new_dist = compute_distribution(creators, reddit_scores, prev_dist)

    # Merge signals (keep freshly parsed + retain existing if today's scrape came back empty)
    merged_signals = yt_signals + reddit_signals
    if merged_signals:
        seen = set()
        deduped = []
        for s in merged_signals:
            if s["url"] not in seen:
                seen.add(s["url"])
                deduped.append({k: v for k, v in s.items() if k != "rank_score"})
        data["signals"] = deduped[:8]

    # Update rolling 14-day history & 24h delta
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
    data["delta_24h"] = {
        k: int(new_dist[k] - int(baseline.get(k, new_dist[k])))
        for k in ("Ezomyte", "Maraketh", "Karui")
    }
    data["api_probe"] = api_probe
    data["meta"]["last_updated_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    data["meta"]["last_parse_status"] = f"{reddit_msg} | {yt_msg}"

    discord_msg = post_discord_briefing(data)
    print(f"Parse complete: {data['meta']['last_parse_status']} | {discord_msg}")

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
