import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin
import requests

SOURCES = [
    "https://iptv-kbtvpro.vercel.app/aynaott/bestiptv.m3u8",
    "https://iptv-kbtvpro.vercel.app/Bangladesh/isp/best/kb.m3u8",
    "https://raw.githubusercontent.com/Mrbotrx/BD-OTT-PLAYLIST/refs/heads/main/kb_go_playlist.m3u8",
]

OUTPUT_FILE = "Combined_Live_TV.m3u"
DEDUPLICATE_BY = "url"
REQUEST_TIMEOUT = 20

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "*/*",
}


def normalize_url(url: str) -> str:
    return url.strip()


def extract_channel_key(extinf: str, stream_url: str) -> str:
    if DEDUPLICATE_BY == "url":
        return stream_url.strip().lower()
    if DEDUPLICATE_BY == "name":
        match = re.search(r",(.+)$", extinf)
        name = match.group(1).strip().lower() if match else extinf.strip().lower()
        return re.sub(r"\s+", " ", name)
    return f"{extinf}|{stream_url}"


def is_header_comment(line: str, seen_first_extinf: bool) -> bool:
    if line.startswith("#EXTM3U"):
        return True
    if line.startswith("#PLAYLIST"):
        return True
    if not seen_first_extinf and line.startswith("#"):
        return True
    return False


def parse_m3u_entries(content: str, base_url: str) -> List[Dict[str, Optional[str]]]:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    entries: List[Dict[str, Optional[str]]] = []

    pending_extinf: Optional[str] = None
    pending_props: List[str] = []
    seen_first_extinf = False

    for line in lines:
        if line.startswith("#EXTINF:"):
            seen_first_extinf = True
            pending_extinf = line
            continue

        if is_header_comment(line, seen_first_extinf):
            continue

        if line.startswith("#"):
            pending_props.append(line)
            continue

        resolved_url = urljoin(base_url, line)
        entries.append(
            {
                "extinf": pending_extinf or "#EXTINF:-1,Unknown Channel",
                "props": list(pending_props),
                "url": resolved_url,
            }
        )
        pending_extinf = None
        pending_props.clear()

    return entries


def fetch_playlist(url: str) -> Tuple[str, List[Dict[str, Optional[str]]]]:
    resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    entries = parse_m3u_entries(resp.text, url)
    return resp.text, entries


def build_combined_playlist() -> str:
    seen_keys = set()
    merged_entries: List[Dict[str, Optional[str]]] = []
    source_stats: List[str] = []

    for source_url in SOURCES:
        try:
            _, entries = fetch_playlist(source_url)
            added = 0
            for entry in entries:
                key = extract_channel_key(entry["extinf"] or "", entry["url"] or "")
                if DEDUPLICATE_BY != "none" and key in seen_keys:
                    continue
                if DEDUPLICATE_BY != "none":
                    seen_keys.add(key)
                merged_entries.append(entry)
                added += 1
            source_stats.append(f"{source_url} -> {added} added (parsed {len(entries)})")
        except requests.RequestException as exc:
            source_stats.append(f"{source_url} -> FAILED ({exc})")

    output_lines: List[str] = ["#EXTM3U"]
    for entry in merged_entries:
        output_lines.append(entry["extinf"] or "#EXTINF:-1,Channel")
        for prop in entry["props"] or []:
            output_lines.append(prop)
        output_lines.append(normalize_url(entry["url"] or ""))

    playlist_text = "\n".join(output_lines) + "\n"

    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(playlist_text)

    for stat in source_stats:
        print(stat)
    print(f"Saved {len(merged_entries)} total channels to {OUTPUT_FILE}")

    return playlist_text


if __name__ == "__main__":
    build_combined_playlist()
