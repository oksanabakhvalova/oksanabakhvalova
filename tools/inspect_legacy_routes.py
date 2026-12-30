"""Read-only public HTTP diagnostics. UA comparisons are not verified crawler visits."""
import concurrent.futures
import json
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://oksanabakhvalova.ru"
OLD = ["/p/skill/", "/p/neuro/", "/p/ivpuls/", "/p/contacts/", "/p/agency/",
       "/p/about/", "/m/19687c/", "/p/book/", "/p/book", "/p/10d909e/",
       "/m/18c6af/", "/p/speak/", "/go/dzen", "/p/speaker/", "/p/consult/", "/p/synthetics/"]
AGENTS = ["Googlebot", "YandexBot", "bingbot", "OAI-SearchBot", "GPTBot"]
BROWSER = "Mozilla/5.0 (compatible; OKB-Site-Audit/1.0)"
class Canonical(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = None
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "link" and "canonical" in d.get("rel", "").lower().split():
            self.canonical = d.get("href")

def inspect(url, agent):
    chain = []
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            chain.append({"from": req.full_url, "status": code, "to": newurl})
            target = urllib.parse.urlsplit(newurl)
            if target.scheme not in ("http", "https") or target.hostname not in (
                "oksanabakhvalova.ru", "www.oksanabakhvalova.ru"):
                return None
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    record = {"url": url, "agent": agent, "redirects": chain}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "text/html,application/xml,text/plain,*/*"})
        with urllib.request.build_opener(Redirect()).open(req, timeout=10) as r:
            record.update(status=r.status, final=r.geturl(), content_type=r.headers.get("Content-Type"), x_robots_tag=r.headers.get("X-Robots-Tag"))
            data = r.read(2_000_000)
            if "text/html" in (record["content_type"] or ""):
                parser = Canonical()
                parser.feed(data.decode("utf-8", errors="replace"))
                record["canonical"] = parser.canonical
    except urllib.error.HTTPError as e:
        record.update(status=e.code, final=e.geturl(), location=e.headers.get("Location"))
    except Exception as e:
        record["error"] = type(e).__name__ + ": " + str(e)
    return record

def main():
    root = ET.parse(Path(__file__).resolve().parents[1] / "sitemap.xml").getroot()
    canonical = [x.text for x in root.findall("{*}url/{*}loc") if x.text and x.text.startswith(BASE + "/")]
    jobs = [(url, BROWSER) for url in canonical + [BASE + path for path in OLD]]
    jobs += [(BASE + path, ua) for ua in AGENTS for path in ("/", "/blog/chatgpt-projects-and-automation/", "/robots.txt")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for record in executor.map(lambda job: inspect(*job), jobs):
            print(json.dumps(record, ensure_ascii=False))
    print("UA tests compare HTTP responses only; they do not prove access for authenticated crawler IPs or indexing.")

if __name__ == "__main__":
    main()
