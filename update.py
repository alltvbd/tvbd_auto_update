
import re
import requests
from pathlib import Path

MASTER_URL = (
    "https://raw.githubusercontent.com/alltvbd/bd_iptv/"
    "refs/heads/main/mytv.m3u"
)

SOURCES_FILE = "sources.txt"
OUTPUT_FILE = "updated.m3u"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

def download(url):
    response = requests.get(
        url.strip(),
        headers=HEADERS,
        timeout=25
    )
    response.raise_for_status()
    return response.text

def channel_name(extinf):
    match = re.search(r'tvg-name="([^"]+)"', extinf, re.I)
    if match:
        name = match.group(1)
    else:
        name = extinf.split(",", 1)[-1]

    name = re.sub(r"[^a-zA-Z0-9\u0980-\u09FF]", "", name)
    return name.lower()

def get_entries(text):
    lines = text.splitlines()
    entries = []

    for i, line in enumerate(lines):
        if line.startswith("#EXTINF"):
            for j in range(i + 1, len(lines)):
                if lines[j].strip() and not lines[j].startswith("#"):
                    entries.append(
                        (channel_name(line), lines[j].strip())
                    )
                    break

    return entries

def is_working(stream):
    url = stream.split("|", 1)[0]

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=12,
            stream=True
        )
        good = response.status_code in (200, 206)
        response.close()
        return good
    except requests.RequestException:
        return False

def main():
    print("Downloading master playlist...")
    master = download(MASTER_URL)

    sources = []
    for line in Path(SOURCES_FILE).read_text(
        encoding="utf-8"
    ).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            sources.append(line)

    alternatives = {}

    for source in sources:
        try:
            print("Reading source:", source)
            playlist = download(source)

            for name, url in get_entries(playlist):
                if name:
                    alternatives.setdefault(name, []).append(url)

        except Exception as error:
            print("Source skipped:", error)

    lines = master.splitlines()
    updated = 0

    for i, line in enumerate(lines):
        if not line.startswith("#EXTINF"):
            continue

        name = channel_name(line)

        for j in range(i + 1, len(lines)):
            if lines[j].strip() and not lines[j].startswith("#"):
                old_url = lines[j].strip()
                break
        else:
            continue

        if is_working(old_url):
            continue

        print("Channel is down:", name)

        for new_url in alternatives.get(name, []):
            if is_working(new_url):
                lines[j] = new_url
                updated += 1
                print("Replaced:", name)
                break

    Path(OUTPUT_FILE).write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    print("Finished. Updated channels:", updated)
    print("Saved as:", OUTPUT_FILE)

if __name__ == "__main__":
    main()
