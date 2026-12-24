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


def parse_m3u_entries(content: str, base_url: str) -> List[Dict[str, Optional[str]]]:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    entries: List[Dict[str, Optional[str]]] = []

    pending_extinf: Optional[str] = None
    pending_props: List[str] = []

    for line in lines:
        if line.startswith("#EXTM3U"):
            continue
        if line.startswith("#EXTINF:"):
            pending_extinf = line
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
  return entries


def get_headers(stream):
    parts = stream.split("|")
    headers = dict(HEADERS)

    for item in parts[1:]:
        if "=" not in item:
            continue

        key, value = item.split("=", 1)
        key = key.strip().lower()

        if key == "user-agent":
            headers["User-Agent"] = value
        elif key == "referer":
            headers["Referer"] = value
        elif key == "cookie":
            headers["Cookie"] = value

    return parts[0].strip(), headers


def is_working(stream):
    url, headers = get_headers(stream)

    try:
        with requests.get(
            url,
            headers=headers,
            timeout=TIMEOUT,
            stream=True
        ) as response:

            if response.status_code not in (200, 206):
                return False

            data = next(response.iter_content(8192), b"")

            if not data:
                return False

            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if (
                ".m3u8" in url.lower()
                or "mpegurl" in content_type
            ):
                return b"#EXTM3U" in data

            return True

    except requests.RequestException as error:
        print("Stream check error:", error)
        return False


def build_alternatives(source_urls):
    alternatives = {}

    for source in source_urls:
        try:
            print("Reading source:", source)
            playlist = download(source)

            for entry in parse_playlist(playlist, source):
                for name in entry["names"]:
                    alternatives.setdefault(
                        name, []
                    ).append(entry["url"])

        except Exception as error:
            print("Source skipped:", source, error)

    return alternatives


def find_alternatives(names, alternatives):
    found = []

    # Exact name match only. No fuzzy matching.
    for name in names:
        found.extend(alternatives.get(name, []))

    return list(dict.fromkeys(found))


def main():
    master_path = Path(MASTER_FILE)
    source_path = Path(SOURCES_FILE)

    if not master_path.exists():
        raise FileNotFoundError("updated.m3u not found")

    if not source_path.exists():
        raise FileNotFoundError("sources.txt not found")

    original = master_path.read_text(
        encoding="utf-8-sig"
    )

    if "#EXTM3U" not in original[:200]:
        raise ValueError("Invalid M3U playlist")

    source_urls = [
        line.strip()
        for line in source_path.read_text(
            encoding="utf-8-sig"
        ).splitlines()
        if line.strip()
        and not line.strip().startswith("#")
    ]

    print("Building alternative channel list...")
    alternatives = build_alternatives(source_urls)

    lines = original.splitlines()
    entries = parse_playlist(original)

    down = 0
    updated = 0
    not_found = 0
    report = []

    print("Checking main playlist...")

    for entry in entries:
        old_url = entry["url"]
        names = entry["names"]
        line_index = entry["line_index"]

        if is_working(old_url):
            continue

        down += 1
        channel = names[0] if names else "Unknown"

        print("Channel is down:", channel)
        report.append("DOWN: " + channel)

        candidates = find_alternatives(
            names, alternatives
        )

        replacement = None

        for candidate in candidates:
            if candidate == old_url:
                continue

            print("Testing alternative:", channel)

            if is_working(candidate):
                replacement = candidate
                break

        if replacement:
            lines[line_index] = replacement
            updated += 1
            report.append("UPDATED: " + channel)
            print("Replaced:", channel)

        else:
            not_found += 1
            report.append(
                "OLD LINK KEPT: " + channel
            )
            print("Old link kept:", channel)

    result = "\n".join(lines) + "\n"

    master_path.write_text(
        result,
        encoding="utf-8"
    )

    report_text = [
        "IPTV AUTO UPDATE REPORT",
        "-----------------------",
        "Total channels: " + str(len(entries)),
        "Channels down: " + str(down),
        "Channels updated: " + str(updated),
        "Old links kept: " + str(not_found),
        "",
        *report
    ]

    Path(REPORT_FILE).write_text(
        "\n".join(report_text) + "\n",
        encoding="utf-8"
    )

    print("--------------------------------")
    print("Total channels:", len(entries))
    print("Channels down:", down)
    print("Channels updated:", updated)
    print("Old links kept:", not_found)
    print("Saved:", MASTER_FILE)
    print("Report:", REPORT_FILE)
    print("--------------------------------")


if __name__ == "__main__":
    main()
