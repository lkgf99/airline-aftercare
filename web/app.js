/* Same-origin UI. Every dynamic string is rendered with textContent. */
const $ = id => document.getElementById(id);
let csrf = '', conversation = null, selected = null, busy = false;
const money = n => new Intl.NumberFormat('zh-CN', {style:'currency', currency:'USD'}).format(n / 100);
function el(tag, text, className) { const e = document.createElement(tag); if(text !== undefined) e.textContent=text; if(className) e.className=className; return e; }
function notice(text) { $('notice').textContent = text; }
async function api(path, body) {
  const response = await fetch(path, {method: body === undefined ? 'GET':'POST', credentials:'same-origin', headers:{'Content-Type':'application/json', 'X-CSRF-Token':csrf}, ...(body === undefined ? {} : {body:JSON.stringify(body)})});
  const data = await response.json(); if(!response.ok) throw new Error(data.message || data.detail?.[0]?.msg || data.error || '请求失败'); return data;
}
function message(role,text) { $('chat').append(el('div',text,`message ${role}`)); $('chat').scrollTop=$('chat').scrollHeight; }
function renderEvidence(items) { $('evidence').replaceChildren(); for(const p of items){const d=el('details');d.append(el('summary',p.title),el('p',p.text),el('small',p.source));$('evidence').append(d);} }
function renderOffers(offers) {
  $('offers').replaceChildren();$('offer-count').textContent=String(offers.length);
  if(!offers.length) $('offers').append(el('div','当前没有可办理方案。补齐条件或调整日期后重新报价。','empty'));
  for(const o of offers){const box=el('article',undefined,'offer');box.append(el('h3',o.action==='cancel'?'整单退票':'改签方案'),el('div',o.action==='cancel'?'原路模拟退款':o.flights.map(f=>`${f.flight_number} · ${f.date}`).join(' / '),'meta'),el('div',`${o.delta_minor<0?'退回':'补收'} ${money(Math.abs(o.delta_minor))}`,'amount'));const dl=el('dl');for(const line of o.lines){const row=el('div');row.append(el('dt',line.label),el('dd',money(line.amount_minor)));dl.append(row);}box.append(dl,el('p',`有效至 ${new Date(o.expires_at).toLocaleTimeString()} · ${o.status}`,'meta'));const button=el('button','查看并确认','primary');button.disabled=!['QUOTED','CONFIRMED'].includes(o.status)||Date.parse(o.expires_at)<=Date.now();button.addEventListener('click',()=>confirmOffer(o,button));box.append(button);$('offers').append(box);}
}
async function confirmOffer(o,button){
  $('confirm-text').textContent=`订单 ${o.reservation_id}：${o.action==='cancel'?'整单退票':o.flights.map(f=>`${f.date} ${f.flight_number}`).join(' / ')}。${o.delta_minor<0?'退回':'补收'} ${money(Math.abs(o.delta_minor))}。`;
  const dialog=$('confirm-dialog');dialog.returnValue='';dialog.showModal();
  const choice=await new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue),{once:true}));if(choice!=='confirm')return;
  button.disabled=true;notice('正在校验方案版本并办理本地模拟操作…');
  try{const confirmation=await api('/api/confirmations',{offer_id:o.id,fingerprint:o.fingerprint});const key=`ui-${o.id}`;const result=await api('/api/operations',{offer_id:o.id,confirmation_id:confirmation.id,idempotency_key:key});notice(`模拟办理成功：${result.reservation_id}${result.idempotent?'（重复请求返回原结果）':''}`);await refresh();}
  catch(e){notice(e.message+' 如发生连接中断，请先刷新核对操作记录，不要直接生成另一笔操作。');await refresh().catch(()=>{});}
}
async function refresh(){const data=await api('/api/workspace');$('clock').textContent=data.clock;$('balance').textContent=money(data.user.gift_balance_minor);$('orders').replaceChildren();for(const r of data.reservations){const b=el('button',undefined,'order'+(selected===r.reservation_id?' selected':''));b.type='button';b.append(el('strong',r.reservation_id),el('div',`${r.origin} → ${r.destination}`,'route'),el('small',r.flights.map(f=>`${f.date} ${f.flight_number}`).join(' / ')),el('div',`${r.cabin} · v${r.version} · ${r.status==='cancelled'?'已取消':'有效'}`,'order-meta'));b.addEventListener('click',()=>{selected=r.reservation_id;$('form-order').value=selected;$('message').value=selected+' ';refresh().catch(e=>notice(e.message));});$('orders').append(b);}
  $('events').replaceChildren();const names={'offers.quoted':'方案已生成','offer.confirmed':'方案已明确确认','operation.succeeded':'模拟办理成功','request.revised':'旧方案已作废','conversation.turn':'会话已保存','case.opened':'人工复核工单'};for(const event of data.events.slice(0,20)){const row=el('div',undefined,'event');row.append(el('small',event.created_at),el('span',`${names[event.kind]||event.kind} · ${event.data.reservation_id||event.data.conversation_id||''}`));$('events').append(row);} $('cases').replaceChildren();for(const c of data.cases)$('cases').append(el('p',`${c.reservation_id} · ${c.status} · ${c.id.slice(-8)}`,'muted'));renderOffers(data.offers.slice(0,5));await loadConversations();}
async function loadConversations(){const list=await api('/api/conversations');$('sessions').replaceChildren();for(const c of list.slice(0,8)){const b=el('button',`${c.facts.reservation_id||'待选订单'} · ${c.turn} 轮`);b.onclick=()=>{conversation=c.id;$('chat').replaceChildren();for(const m of c.history)message(m.role,m.content);renderFacts(c.facts);notice('已恢复保存的会话事实；旧方案是否可办仍会重新校验。');};$('sessions').append(b);}}
function renderFacts(facts){$('facts').replaceChildren();for(const [key,value]of Object.entries(facts))$('facts').append(el('span',`${key}: ${value}`));}
async function send(text,patch){if(busy)return;busy=true;$('send').disabled=true;notice('');message('user',text);try{const result=await api('/api/chat',{message:text,conversation_id:conversation,...(patch?{patch}:{})});conversation=result.conversation_id;message('assistant',result.reply);renderFacts(result.facts);await refresh();renderOffers(result.offers);renderEvidence(result.evidence);}catch(e){notice(e.message);}finally{busy=false;$('send').disabled=false;}}
$('composer').addEventListener('submit',e=>{e.preventDefault();const text=$('message').value.trim();if(text){$('message').value='';send(text);}});
$('structured').addEventListener('submit',e=>{e.preventDefault();const patch={reservation_id:$('form-order').value.trim().toUpperCase(),action:$('form-action').value,scope:'all',...($('form-action').value==='change'?{date:$('form-date').value}:{reason:$('form-reason').value})};send('按明确条件整理方案',patch);});
$('new-chat').onclick=()=>{conversation=null;$('chat').replaceChildren();$('facts').replaceChildren();message('assistant','新会话已开始，请提供订单与诉求。');};
$('refresh').onclick=()=>refresh().catch(e=>notice(e.message));
$('review-case').onclick=async()=>{if(!selected){notice('请先选择一张订单。');return;}try{const c=await api('/api/cases/'+encodeURIComponent(selected),{});notice(c.notice);await refresh();}catch(e){notice(e.message);}};
document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{$('message').value=b.dataset.prompt;$('message').focus();});
$('user').onchange=async()=>{conversation=null;selected=null;$('chat').replaceChildren();$('facts').replaceChildren();try{const s=await api('/api/demo-session',{user_id:$('user').value});csrf=s.csrf;await refresh();message('assistant','已切换隔离模拟用户，旧会话不会跨用户恢复。');}catch(e){notice(e.message);}};
async function boot(){try{let s;try{s=await api('/api/session');}catch{s=await api('/api/demo-session',{user_id:'alice'});}csrf=s.csrf;$('user').value=s.user_id;await refresh();renderEvidence(await api('/api/policies'));}catch(e){notice(e.message);}}
boot();
