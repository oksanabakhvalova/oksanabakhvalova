"""Verify ten-article rehearsal without publishing."""
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from html.parser import HTMLParser
import xml.etree.ElementTree as ET
import re
ROOT = Path(__file__).resolve().parents[1]
BASE = "https://oksanabakhvalova.ru"
SLUGS = ["year-review-with-ai","ai-subscription-audit","business-website-errors","ai-photo-preserve-likeness"]
RSS_NS = "{http://purl.org/rss/1.0/modules/content/}"
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
items = ET.parse(ROOT / "feed.xml").getroot().findall("./channel/item")
urls = [x.findtext("link") for x in items]
assert len(items) == 10 and len(set(urls)) == 10, (len(items), urls)
sitemap = {x.text for x in ET.parse(ROOT / "sitemap.xml").getroot().iter(SM+"loc")}
catalog = (ROOT / "blog/index.html").read_text(encoding="utf-8")
assert len(re.findall(r'<article class="journal-card"', catalog)) == 10
class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            p = urlsplit(a["href"])
            if p.hostname == "oksanabakhvalova.ru":
                q = parse_qs(p.query)
                assert q.get("utm_source") == ["dzen"]
                assert q.get("utm_medium") == ["referral"]
                assert q.get("utm_content") == ["article"]
                assert len(q.get("utm_campaign", [])) == 1
                self.links += 1
for x in items:
    url = x.findtext("link")
    assert url in sitemap
    assert x.findtext("guid") == url
    assert x.findtext("pubDate")
    body = x.findtext(RSS_NS+"encoded")
    assert body and len(re.sub(r"<[^>]+>", "", body)) > 500, url
    assert not re.search(r'<script|<nav|data:image|mc\.yandex\.ru/watch', body)
    assert x.find("enclosure") is not None
    c = Check()
    c.feed(body)
    assert c.links > 0, url
for slug in SLUGS:
    url = BASE + "/blog/" + slug + "/"
    assert url in urls and url in sitemap and f'href="/blog/{slug}/"' in catalog
    source = (ROOT / "blog" / slug / "index.html").read_text(encoding="utf-8")
    assert "utm_source=" not in source
    print("HOLIDAY_REHEARSAL_OK", slug)
print("RSS_REHEARSAL_OK 10 items, unique stable GUIDs, catalog, sitemap, full text, UTM, draft-only")
