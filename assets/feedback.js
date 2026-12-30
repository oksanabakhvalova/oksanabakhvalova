(() => {
  'use strict';
  const match=location.pathname.match(/^\/blog\/([a-z0-9][a-z0-9-]{0,99})\/$/);
  const article=document.querySelector('#article.journal-prose');
  if(!match||!article)return;
  const slug=match[1];
  const endpoint='/feedback/api.php';
  const policy=document.querySelector('meta[name="okb-feedback-consent-url"]')?.content;
  // No form until an approved consent document URL is supplied by the article template.
  if(!policy)return;
  let policyUrl;try{policyUrl=new URL(policy,location.origin);if(policyUrl.protocol!=='https:')return;}catch{return;}
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  const block=node('section',undefined,'article-feedback');block.id='discussion';block.setAttribute('aria-labelledby','feedback-title');
  const heading=node('h2','Была полезна статья?');heading.id='feedback-title';block.append(heading);
  const buttons=node('div',undefined,'feedback-actions');const like=node('button','♡ Загрузка…','feedback-action');like.type='button';like.disabled=true;like.setAttribute('aria-pressed','false');
  const share=node('button','Поделиться','feedback-action');share.type='button';buttons.append(like,share);block.append(buttons);
  const status=node('p','Загрузка обсуждения…','feedback-status');status.setAttribute('role','status');block.append(status);
  const title=node('h2','Обсуждение статьи');block.append(title);
  const form=node('form');form.hidden=true;
  const field=(labelText,tag,attrs)=>{const label=node('label',labelText);const input=node(tag);Object.entries(attrs).forEach(([k,v])=>input.setAttribute(k,v));label.append(input);form.append(label);return input;};
  const name=field('Имя','input',{name:'name',maxlength:'80',autocomplete:'name',required:''});
  const email=field('Электронная почта','input',{name:'email',type:'email',maxlength:'254',autocomplete:'email',required:''});
  form.append(node('p','Почта не публикуется.','feedback-help'));
  const body=field('Комментарий','textarea',{name:'body',maxlength:'2000',rows:'4',minlength:'3',required:''});
  const trap=node('div',undefined,'feedback-trap');trap.setAttribute('aria-hidden','true');const website=node('input');website.name='website';website.tabIndex=-1;website.autocomplete='off';trap.append(website);form.append(trap);
  const consentLabel=node('label',undefined,'feedback-consent');const consent=node('input');consent.type='checkbox';consent.required=true;
  const span=node('span','Согласен(на) на\u00a0обработку персональных данных по\u00a0');const policyLink=node('a','условиям согласия');policyLink.href=policyUrl.href;policyLink.target='_blank';policyLink.rel='noopener noreferrer';span.append(policyLink);consentLabel.append(consent,span);form.append(consentLabel);
  const submit=node('button','Отправить комментарий','button');submit.type='submit';submit.disabled=true;form.append(submit,node('p','Комментарии публикуются после модерации.','feedback-help'));block.append(form);
  const list=node('div',undefined,'feedback-list');block.append(list);article.append(block);
  let state=null;let busy=false;
  const message=(s)=>{status.textContent=s;};
  async function request(payload){const url=payload?endpoint:`${endpoint}?article=${encodeURIComponent(slug)}`;const r=await fetch(url,payload?{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,article:slug,csrf:state?.csrf}),cache:'no-store'}:{credentials:'same-origin',cache:'no-store'});let d;try{d=await r.json();}catch{throw new Error('Обсуждения временно недоступны.');}if(!r.ok)throw new Error(typeof d.error==='string'?d.error:'Обсуждения временно недоступны.');return d;}
  function render(d){if(!Number.isSafeInteger(d.likes)||d.likes<0||typeof d.liked!=='boolean'||typeof d.csrf!=='string'||!Array.isArray(d.comments))throw new Error('Обсуждения временно недоступны.');state=d;like.textContent=`${d.liked?'♥':'♡'} ${d.likes}`;like.setAttribute('aria-pressed',String(d.liked));like.setAttribute('aria-label',`${d.liked?'Убрать отметку':'Поставить отметку'} «Нравится», ${d.likes}`);like.disabled=false;form.hidden=false;submit.disabled=false;list.replaceChildren();if(!d.comments.length)list.append(node('p','Пока нет комментариев. Начните обсуждение.'));for(const c of d.comments){const item=node('article',undefined,'feedback-comment');item.append(node('strong',c.display_name),node('p',c.created_at,'feedback-date'),node('p',c.body,'feedback-message'));if(c.author_reply){const reply=node('div',undefined,'feedback-reply');reply.append(node('strong','Оксана Бахвалова · автор'),node('p',c.author_reply,'feedback-message'));item.append(reply);}list.append(item);}}
  like.addEventListener('click',async()=>{if(busy||!state)return;busy=true;like.disabled=true;try{render(await request({action:'like',liked:!state.liked}));message('');}catch(e){message(e.message);}finally{busy=false;like.disabled=!state;}});
  share.addEventListener('click',async()=>{try{const url=location.origin+location.pathname;if(navigator.share){await navigator.share({title:document.title,url});}else if(navigator.clipboard){await navigator.clipboard.writeText(url);message('Ссылка скопирована.');}else message(url);}catch(e){if(e.name!=='AbortError')message('Не удалось поделиться ссылкой.');}});
  form.addEventListener('submit',async e=>{e.preventDefault();if(!state||submit.disabled)return;submit.disabled=true;try{const d=await request({action:'comment',name:name.value,email:email.value,body:body.value,consent:consent.checked,website:website.value});if(d.accepted!==true)throw new Error('Отправка не подтверждена.');form.reset();message('Комментарий отправлен на\u00a0модерацию.');}catch(e){message(e.message);}finally{submit.disabled=false;}});
  request().then(d=>{render(d);message('');}).catch(e=>{like.disabled=true;form.hidden=true;message(e.message);});
})();
