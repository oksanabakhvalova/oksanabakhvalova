"""Render corrected authorial articles at real 390 and 1200 CSS px iframe viewports."""
import functools
import http.server
import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = next((p for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if (p := shutil.which(n))), None)
if not CHROME:
    raise SystemExit("Chrome unavailable; cannot verify mobile layout")
SLUGS = {"year-review-with-ai": 1, "ai-subscription-audit": 1,
         "business-website-errors": 0, "ai-photo-preserve-likeness": 2}
CASES = [(slug, width, count) for slug, count in SLUGS.items() for width in (390, 1200)]
HARNESS = """<!doctype html><meta charset="utf-8"><title>Editorial regression check</title>
<div id="result">PENDING</div><script>
const cases = CASES_JSON;
const tasks=cases.map(([slug,width,count])=>new Promise(resolve=>{
 const frame=document.createElement("iframe");
 frame.style.cssText="display:block;border:0;width:"+width+"px;height:850px";
 frame.onload=()=>{
  try{
   const d=frame.contentDocument,w=frame.contentWindow;
   const q=(s)=>d.querySelector(s), qa=(s)=>[...d.querySelectorAll(s)];
   const errs=[];
   if(Math.abs(w.innerWidth-width)>1) errs.push("wrong viewport "+w.innerWidth);
   if(d.documentElement.scrollWidth>w.innerWidth+2) errs.push("horizontal overflow "+d.documentElement.scrollWidth);
   if(!q(".journal-toc--clean ul")||q(".journal-toc--clean ol")||
     w.getComputedStyle(q(".journal-toc--clean ul")).listStyleType!=="none") errs.push("TOC numbering");
   if(qa(".journal-toc--clean a").some(a=>!d.querySelector(a.getAttribute("href")))) errs.push("TOC target missing");
   if(qa("article h2").some(h=>h.textContent.trim()==="Источники")) errs.push("source heading");
   if(qa(".journal-prose img").some(i=>/-(cover|diagram-01)\\.png$/.test(i.getAttribute("src")))) errs.push("duplicated graphic");
   let prompts=qa(".journal-prompt");if(prompts.length!==count) errs.push("prompt count");
   for(const p of prompts){
    const b=p.querySelector("button"),t=p.querySelector(".journal-prompt-text");
    if(!b||b.hidden||!t||!t.textContent.trim()) errs.push("copy UI unavailable");
    if(p.getBoundingClientRect().right>w.innerWidth+1||p.scrollWidth>p.clientWidth+1) errs.push("prompt overflow");
   }
   if(slug==="ai-photo-preserve-likeness" && qa("article img[src*='photo-test-']").length!==3) errs.push("missing real comparisons");
   resolve({slug,width,viewport:w.innerWidth,scrollWidth:d.documentElement.scrollWidth,errors:errs});
  }catch(e){resolve({slug,width,errors:[String(e)]});}
 };
 frame.src="/blog/"+slug+"/";document.body.append(frame);
}));
Promise.all(tasks).then(v=>document.querySelector("#result").textContent=JSON.stringify(v));
</script>""".replace("CASES_JSON", json.dumps(CASES))
class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(ROOT),**kwargs)
    def do_GET(self):
        if self.path == "/__editorial_check__":
            self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.end_headers();self.wfile.write(HARNESS.encode())
        else: super().do_GET()
    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self' data:")
        super().end_headers()
    def log_message(self,*args): pass
with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server, tempfile.TemporaryDirectory() as profile:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/__editorial_check__"
    result=subprocess.run([CHROME,"--headless","--disable-gpu","--no-sandbox","--no-first-run","--disable-background-networking",f"--user-data-dir={profile}","--window-size=1440,1000","--virtual-time-budget=12000","--dump-dom",url],capture_output=True,text=True,timeout=90)
    match=re.search(r'<div id="result">(.*?)</div>',result.stdout,re.S)
    if not match or match[1]=="PENDING":
        raise SystemExit("Chrome did not render test results: "+result.stderr[-1000:])
    from html import unescape
    out=json.loads(unescape(match[1]))
    print(json.dumps(out,ensure_ascii=False,indent=2))
    if len(out)!=len(CASES) or any(row["errors"] for row in out):
        raise SystemExit("Editorial viewport regression")
