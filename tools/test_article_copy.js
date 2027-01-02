const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const code = fs.readFileSync(require("node:path").join(__dirname, "../assets/article-copy.js"), "utf8");
async function run(reject) {
  let click, copied, selected=false;
  const button={hidden:true, addEventListener:(n,fn)=>{click=fn}};
  const prompt={querySelectorAll:()=>[{textContent:"Текст 1"},{textContent:"Текст 2"}]};
  const status={textContent:""};
  const panel={querySelector:s=>({".journal-prompt-copy":button,".journal-prompt-text":prompt,".journal-prompt-status":status})[s]};
  vm.runInNewContext(code,{document:{querySelectorAll:()=>[panel],createRange:()=>({selectNodeContents:p=>{assert.equal(p,prompt)}})},window:{getSelection:()=>({removeAllRanges(){},addRange(){selected=true}})},navigator:{clipboard:{writeText:async t=>{if(reject)throw Error("denied");copied=t}}}});
  assert.equal(button.hidden,false);
  await click();
  if(reject){assert.equal(selected,true);assert.match(status.textContent,/Ctrl\+C/);}
  else{assert.equal(copied,"Текст 1\n\nТекст 2");assert.equal(button.textContent,"Скопировано");}
}
(async()=>{await run(false);await run(true);console.log("Copy: success and fallback verified");})().catch(e=>{console.error(e);process.exit(1)});
