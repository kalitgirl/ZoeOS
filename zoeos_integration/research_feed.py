"""Collect AI research updates from configured RSS/Atom feeds.

Network access is explicit and bounded. Feed content is untrusted data, never
instructions. This collector does not install packages or execute findings.
"""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import json
import xml.etree.ElementTree as ET


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def parse_feed(xml_text: str, *, limit: int = 30) -> list[dict]:
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        raise ValueError("DTD and entity declarations are forbidden")
    root = ET.fromstring(xml_text)
    findings = []
    for item in root.iter():
        if _tag(item) not in ("entry", "item"):
            continue
        fields = {}
        for child in item:
            name = _tag(child)
            if name == "link":
                fields.setdefault("link", child.attrib.get("href") or (child.text or "").strip())
            elif name in ("title", "summary", "description", "id", "guid"):
                fields[name] = "".join(child.itertext()).strip()
        link = fields.get("link", "")
        if urlparse(link).scheme != "https":
            continue
        title = fields.get("title", "").strip()
        if not title:
            continue
        findings.append({
            "identifier": (fields.get("id") or fields.get("guid") or link)[:500],
            "title": title[:300],
            "source_url": link,
            "observed_at": datetime.now(timezone.utc).date().isoformat(),
            "capability": "unclassified",
            "summary": (fields.get("summary") or fields.get("description") or "")[:1500],
        })
        if len(findings) >= limit:
            break
    return findings


def collect_feed(url: str, *, timeout: float = 8, max_bytes: int = 1_000_000) -> list[dict]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("feed must be HTTPS")
    if not 0 < timeout <= 30 or not 0 < max_bytes <= 2_000_000:
        raise ValueError("invalid resource limits")
    request = Request(url, headers={"User-Agent": "ZoeOS-ResearchCollector/0.1"})
    with urlopen(request, timeout=timeout) as response:
        if response.geturl() != url:
            raise ValueError("redirects not permitted")
        payload = response.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise ValueError("feed exceeds size limit")
    return parse_feed(payload.decode("utf-8"))


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument("--feed", action="append", required=True, help="Approved HTTPS feed URL")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    found = {}
    for feed in args.feed:
        for item in collect_feed(feed):
            found.setdefault(item["identifier"], item)
    Path(args.output).write_text(json.dumps(list(found.values()), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
