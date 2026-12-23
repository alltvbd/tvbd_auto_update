
import re
import requests
import difflib
from pathlib import Path

MASTER_FILE = "updated.m3u"
SOURCES_FILE = "sources.txt"
REPORT_FILE = "update_report.txt"

HEADERS = {"User-Agent": "Mozilla/5.0"}
TIMEOUT = 20


def download(url):
    response = requests.get(
        url.strip(),
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()
    return response.text


def normalize(name):
    name = name.lower().strip()
    name = re.sub(r"^\d+[\s._-]*", "", name)
    name = re.sub(r"[\s._-]*(hd|fhd|uhd|sd|4k)$", "", name)
    return re.sub(r"[^a-z0-9\u0980-\u09ff]", "", name)


def get_names(extinf):
    names = []

    for field in ("tvg-name", "tvg-id"):
        match = re.search(
            field + r'="([^"]+)"',
            extinf,
            re.I
        )
        if match:
            value = normalize(match.group(1))
            if value:
                names.append(value)

    display = normalize(extinf.split(",", 1)[-1])
    if display:
        names.append(display)

    return list(dict.fromkeys(names))


def parse_playlist(text):
    entries = []
    current = None

    for index, line in enumerate(text.splitlines()):
        line = line.strip()

        if line.startswith("#EXTINF"):
            current = {
                "names": get_names(line),
                "url": None,
                "line_index": None
            }

        elif current and line and not line.startswith("#"):
            current["url"] = line
            current["line_index"] = index
            entries.append(current)
            current = None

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

            for entry in parse_playlist(playlist):
                for name in entry["names"]:
                    alternatives.setdefault(name, []).append(
                        entry["url"]
                    )

        except Exception as error:
            print("Source skipped:", error)

    return alternatives


def find_alternatives(names, alternatives):
    found = []

    for name in names:
        found.extend(alternatives.get(name, []))

    if found:
        return list(dict.fromkeys(found))

    matches = []

    for source_name in alternatives:
        for name in names:
            score = difflib.SequenceMatcher(
                None, name, source_name
            ).ratio()

            if score >= 0.92:
                matches.append((score, source_name))

    matches.sort(reverse=True)

    if not matches:
        return []

    if (
        len(matches) > 1
        and matches[0][0] - matches[1][0] < 0.08
    ):
        return []

    return list(dict.fromkeys(
        alternatives[matches[0][1]]
    ))


def main():
    master_path = Path(MASTER_FILE)
    source_path = Path(SOURCES_FILE)

    if not master_path.exists():
        raise FileNotFoundError("updated.m3u not found")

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
        if line.strip() and not line.strip().startswith("#")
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
            report.append("NO WORKING ALTERNATIVE: " + channel)
            print("No working alternative:", channel)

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
        "No alternative: " + str(not_found),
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
    print("No alternative:", not_found)
    print("Saved:", MASTER_FILE)
    print("Report:", REPORT_FILE)
    print("--------------------------------")


if __name__ == "__main__":
    main()
