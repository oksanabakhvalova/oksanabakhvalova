"""Static and optional public HTTP audit. No analytics events are submitted."""
import argparse, concurrent.futures, json, pathlib, re, subprocess, tempfile
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, unquote
from xml.etree import ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOMAIN = "oksanabakhvalova.ru"
BASE = "https://" + DOMAIN
IP = "37.140.192.44"
EXCLUDED = {".github", "docs", "templates", "tools"}
GOALS = {"cooperation","contact_phone","contact_email","contact_telegram","contact_max","contact_vk",
         "training","neuroclub_payment","neuroclub","speaker_club","ticket_click","mediakit_download",
         "social_vk_group","social_instagram","social_threads","social_tenchat",
         "channel_telegram","channel_vk","channel_max","channel_dzen","channel_vc","article_to_site"}
files = set(subprocess.check_output(["git","ls-files","-z"],cwd=ROOT).decode().strip("\0").split("\0"))
public = sorted(f for f in files if f.split("/")[0] not in EXCLUDED and f not in {".nojekyll","CNAME","BLOG_WORKFLOW.md"})
pages = sorted(f for f in public if f.endswith("index.html"))
errors = []
class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.ids, self.refs, self.meta, self.goals, self.schema = set(), [], {}, set(), []
        self.h1 = self.cta = 0
        self.title = ""
        self.in_title = self.in_schema = False
        self.buf = []
        self.canonical = None
        self.source = (ROOT/path).read_text(encoding="utf-8")
        self.feed(self.source)
        self.close()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"): self.ids.add(a["id"])
        if tag=="h1": self.h1 += 1
        if tag=="title": self.in_title=True
        if tag=="meta": self.meta[a.get("name",a.get("property","")).lower()] = a.get("content","")
        if tag=="link" and "canonical" in a.get("rel","").split(): self.canonical=a.get("href")
        if tag=="a" and a.get("data-metrika-goal"): self.goals.add(a["data-metrika-goal"])
        if tag=="a" and a.get("data-article-home")=="true" and a.get("href")=="/": self.cta+=1
        if tag in {"a","link","img","script","source"}:
            for k in ("href","src"):
                if a.get(k): self.refs.append(a[k])
        if tag=="script" and a.get("type")=="application/ld+json": self.in_schema=True; self.buf=[]
    def handle_data(self,data):
        if self.in_title: self.title+=data
        if self.in_schema: self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=="title": self.in_title=False
        if tag=="script" and self.in_schema:
            self.schema.append(json.loads("".join(self.buf))); self.in_schema=False

def public_url(name):
    return BASE+"/"+(name[:-len("index.html")] if name.endswith("index.html") else name)

parsed = {p:Page(p) for p in pages}
sitemap = {e.text for e in ET.parse(ROOT/"sitemap.xml").getroot().findall("{*}url/{*}loc")}
all_goals=set()
links=0
for name,p in parsed.items():
    expected=public_url(name)
    if name!="corporate/index.html":
        for key in ["description","og:title","og:description","og:image"]:
            if not p.meta.get(key): errors.append(name+" missing "+key)
        if not p.title.strip() or p.h1!=1 or p.canonical!=expected or expected not in sitemap:
            errors.append(name+" title/H1/canonical/sitemap")
        if not p.schema: errors.append(name+" no JSON-LD")
        init=re.findall(r"ym\s*\(\s*114965110\s*,\s*['\"]init['\"]\s*,\s*\{[^}]*\}",p.source)
        if len(init)!=1 or not re.search(r"webvisor\s*:\s*true",init[0] if init else ""):
            errors.append(name+" Metrica initialization")
        if p.goals and "reachGoal" not in p.source: errors.append(name+" missing goal handler")
        if name.startswith("blog/") and name.count("/")>1 and (p.cta!=1 or "article" not in p.ids or "article_to_site" not in p.goals):
            errors.append(name+" article CTA or anchor")
        all_goals |= p.goals
    for ref in p.refs:
        u=urlsplit(urljoin(expected,ref))
        if u.scheme not in ("http","https") or u.hostname!=DOMAIN: continue
        target=unquote(u.path).lstrip("/")
        if not target or target.endswith("/"): target+="index.html"
        elif target not in public and target+"/index.html" in public: target+="/index.html"
        links+=1
        if target not in public: errors.append(name+" missing "+ref)
        elif u.fragment and target in parsed and unquote(u.fragment) not in parsed[target].ids:
            errors.append(name+" missing fragment "+ref)
if all_goals != GOALS: errors.append("Unexpected goal identifiers: "+str(sorted(all_goals)))
print(f"Source: {len(pages)-1} canonical pages, {links} internal references, {len(all_goals)} goal identifiers, {len(errors)} errors")
args=argparse.ArgumentParser()
args.add_argument("--live",action="store_true")
if args.parse_args().live:
    for ns in ("ns1.reg.ru","ns2.reg.ru","1.1.1.1","8.8.8.8"):
        for host,kind,expected in [(DOMAIN,"A",[IP]),(DOMAIN,"AAAA",[]),("www."+DOMAIN,"CNAME",[DOMAIN+"."])]:
            p=subprocess.run(["dig","@"+ns,host,kind,"+short","+time=3","+tries=1"],capture_output=True,text=True)
            actual=p.stdout.strip().splitlines()
            print("DNS",ns,host,kind,actual)
            if p.returncode or actual!=expected: errors.append("DNS "+ns+" "+host+" "+kind)
    def request(url, follow=False):
        with tempfile.TemporaryDirectory() as tmp:
            out=pathlib.Path(tmp)/"body"
            args=["curl","-sS","--connect-timeout","8","--max-time","60","-o",str(out),"-w","%{http_code}\t%{remote_ip}\t%{url_effective}\t%{num_redirects}"]
            if follow: args+=["-L","--max-redirs","5"]
            p=subprocess.run(args+[url],capture_output=True,text=True)
            return p.returncode,p.stdout.split("\t"),out.read_bytes() if out.exists() else b""
    def verify_file(name):
        code,fields,data=request(public_url(name))
        ok=not code and fields[:2]==["200",IP] and data==(ROOT/name).read_bytes()
        return name,ok,fields[:2]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(verify_file,public))
    for name,ok,fields in results:
        print("Public file",name,ok,fields)
        if not ok: errors.append("Public file "+name)
    suffix="/blog/website-with-chatgpt/?utm_source=migration_check&utm_medium=test"
    target=urlsplit(BASE+suffix)
    for prefix in ("http://"+DOMAIN,"http://www."+DOMAIN,"https://www."+DOMAIN):
        code,fields,_=request(prefix+suffix,True)
        actual=urlsplit(fields[2]) if len(fields)==4 else urlsplit("")
        ok=not code and len(fields)==4 and fields[:2]==["200",IP] and actual.scheme=="https" and actual.hostname==DOMAIN and actual.port in (None,443) and actual.path==target.path and actual.query==target.query and int(fields[3])>=1
        print("Redirect",prefix,ok,fields)
        if not ok: errors.append("Redirect "+prefix)
    code,fields,data=request(BASE+"/migration-check-nonexistent-404")
    print("404 status and custom content",fields[:2], "Страница не найдена" in data.decode("utf-8",errors="replace"))
    if code or fields[:2]!=["404",IP] or "Страница не найдена" not in data.decode("utf-8",errors="replace"): errors.append("404 response or custom content")
    for path in ("/docs/EDITORIAL_STANDARD.md","/templates/article.html.txt","/tools/generate_blog_indexes.py","/.github/workflows/reg-ru-deploy.yml"):
        code,fields,_=request(BASE+path)
        print("Nonpublic path",path,fields[:2])
        if code or not fields or fields[0] not in ("403","404"): errors.append("Nonpublic path "+path)
    for url in ("https://ivpuls.ru/","https://printms.ru/","https://oksanabakhvalova.github.io/ai/","https://oksanabakhvalova.github.io/newyear2026/"):
        code,fields,_=request(url,True)
        print("Other project (availability only)",url,fields,"curl exit",code)
    print(f"Live public content: {sum(ok for _,ok,_ in results)}/{len(public)} exact files")
if errors:
    print("\n".join(errors))
    raise SystemExit(1)
print("Audit passed.")
