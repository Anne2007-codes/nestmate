// Nestmate live API layer. Load AFTER app.js.
const API = 'https://nestmate-1-jzwg.onrender.com'; // <-- put your Render URL here (no trailing slash)
const L = {cards:[], matches:[], msgs:[], rooms:[], mid:null, me:null, id:''};
const store = {get:k=>{try{return localStorage.getItem(k)}catch(e){return null}}, set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}}};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const val = id => document.getElementById(id)?.value.trim();

async function api(path, method='GET', body, retry=true){
  const t = store.get('at');
  const r = await fetch(API+'/api/v1'+path, {method, headers:{'Content-Type':'application/json', ...(t?{Authorization:'Bearer '+t}:{})}, body:body?JSON.stringify(body):undefined});
  if(r.status===401 && retry && store.get('rt')){
    const x = await fetch(API+'/api/v1/auth/refresh', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({refresh_token:store.get('rt')})});
    if(x.ok){tokens(await x.json()); return api(path,method,body,false)}
    store.set('at',''); store.set('rt',''); S.step=0; S.land=false; render();
  }
  const d = r.status===204 ? null : await r.json();
  if(!r.ok) throw new Error(d?.error?.message || 'Request failed ('+r.status+')');
  return d;
}
const tokens = t => {store.set('at',t.access_token); store.set('rt',t.refresh_token)};
const field = (id,ph,type='text') => `<div class="lab">${ph}</div><input id="${id}" type="${type}" style="background:#efeaff" aria-label="${ph}">`;
const sel = (id,label,opts) => `<div class="lab">${label}</div><select id="${id}">${opts.map(o=>`<option value="${o}">${o.replace(/_/g,' ')}</option>`).join('')}</select>`;

signup = () => `<div class="card w" style="max-width:460px;margin:40px auto">${[
  `<h2>Sign in</h2>${field('ident','Phone or email')}<p><button class="btn gr" data-l="otp">Send code</button></p>`,
  `<h2>Enter the 6-digit code</h2>${field('code','Code')}${field('fname','Full name (new accounts)')}<p><button class="btn gr" data-l="verify">Verify</button></p>`,
  `<h2>Your profile</h2>${field('age','Age','number')}${field('city','City')}${field('area','Area')}${sel('gender','Gender',['female','male','non_binary','other'])}${sel('room','Room',['needs_room','has_room'])}${sel('sleep','Sleep',['early_bird','night_owl','flexible'])}${sel('clean','Cleanliness',['very_clean','average','relaxed'])}${sel('smoke','Smoking',['never','outside_only','regularly'])}${sel('food','Food',['veg','non_veg','egg','jain'])}<p><button class="btn gr" data-l="profile">Start matching</button></p>`
][S.step]}</div>`;

const title = r => esc(r.title.replace(/^Demo room \d+: /,''));
const tags = p => [['sleep_schedule','Sleep'],['cleanliness','Clean'],['smoking','Smokes'],['food_habit','Food']].filter(([k])=>p.tags?.[k]).map(([k,l])=>`<span class="chip">${l}: ${esc(p.tags[k].replace(/_/g,' '))}</span>`).join('');
const navBtn = (tab,label,cls='') => `<button class="btn sm ${cls}" data-a="tab" data-v="${tab}">${label}</button>`;
const roomCard = (r,w) => `<div class="card w ${w}" style="padding:0"><div style="height:120px">${room(['#ffb347','#ff8fa3','#5fd3a6','#8ec5ff'][r.id%4])}</div><div style="padding:14px 16px"><b>${title(r)}</b><p>${esc(r.area||r.city)} · ${inr(r.rent_per_person)}/mo</p>${r.tiffin_included?'<span class="tag">Tiffin included</span>':''}</div></div>`;
V.home = () => {const p=L.cards[0]; return `<div class="card c12"><h2>Hello, ${esc(L.me?.full_name||'there')}</h2><p>Find your flatmate, then share your tiffin.</p><div class="row">${navBtn('discover','Start swiping')}<button class="btn sm w" data-l="logout">Log out</button></div></div>
${p?`<div class="card w c4" style="padding:0"><div style="height:220px">${person(p.user_id%8)}</div><div style="padding:14px 16px"><h3>${esc(p.full_name)}, ${esc(p.age)}</h3><p>${p.compatibility?.score??'–'}% match · ${esc(p.area||p.city)}</p>${navBtn('discover','View','k')}</div></div>`:''}
<div class="card c4"><h3>Your matches</h3>${L.matches.slice(0,3).map(m=>`<div class="day"><b>${esc(m.other_user.full_name)}</b><span>${m.compatibility_score??'–'}%</span></div>`).join('')||'<p>No matches yet.</p>'}${navBtn('chats','Open chats')}</div>
<div class="card d c4"><h3>Tiffin for your flat</h3><p>Choose your diet, skip meals and pay only your share.</p>${navBtn('tiffin','Manage plan')}<h3 style="margin-top:16px">Rent and rules</h3><p>Split rent and draft a roommate agreement.</p>${navBtn('flat','Open flat')}</div>
${L.rooms.slice(0,3).map(r=>roomCard(r,'c4')).join('')}`};
V.discover = () => {const p=L.cards[0]; return p ? `<div class="card w c4" style="padding:0"><div style="height:320px">${person(p.user_id%8)}</div></div><div class="card w c8"><h2>${esc(p.full_name)}, ${esc(p.age)}</h2><p>${esc(p.area||p.city)} · ${esc(p.occupation)}</p><p>${esc(p.bio)}</p><div>${tags(p)}</div>${p.compatibility?.score!=null?`<p><b>${p.compatibility.score}% match</b></p>`:''}<div class="act"><button class="round" data-l="skip" aria-label="Skip">✕</button><button class="round co" data-l="like" aria-label="Like">♥</button></div></div>` : `<div class="card c12"><h2>No one new right now</h2></div>`};
const bubbles = () => L.msgs.map(m=>`<div class="b ${m.sender_id===L.me?.id?'me':''}">${esc(m.body)}</div>`).join('');
V.chats = () => !L.matches.length ? `<div class="card c12"><h2>No matches yet</h2></div>` : `<div class="card c4">${L.matches.map(m=>`<button class="chip ${m.id===L.mid?'on':''}" data-l="open" data-v="${m.id}">${esc(m.other_user.full_name)}</button>`).join('')}</div><div class="card w c8"><div class="msgs" id="msgs">${bubbles()}</div><div class="row" style="flex-wrap:nowrap"><input type="text" id="msg" style="background:#efeaff" aria-label="Message"><button class="btn gr sm" data-l="send">Send</button><button class="btn sm k" data-l="consent">Share number</button></div></div>`;
V.rooms = () => L.rooms.map(r=>roomCard(r,'c4')).join('') || '<div class="card c12">No rooms listed yet.</div>';

async function load(){
  L.me = L.me || await api('/users/me');
  if(S.tab==='home'||S.tab==='discover') L.cards = (await api('/discovery')).items;
  if(S.tab==='home') L.matches = await api('/matches');
  if(S.tab==='home'||S.tab==='rooms') L.rooms = (await api('/listings')).items;
  if(S.tab==='chats'){L.matches = await api('/matches'); L.mid = L.mid || L.matches[0]?.id; if(L.mid) L.msgs = await api(`/matches/${L.mid}/messages`)}
  render();
}
const actions = {
  async otp(){L.id=val('ident'); const d=await api('/auth/request-otp','POST',{identifier:L.id}); S.step=1; setTimeout(()=>{const c=document.getElementById('code'); if(c&&d.debug_otp) c.value=d.debug_otp})},
  async verify(){const d=await api('/auth/verify-otp','POST',{identifier:L.id, code:val('code'), ...(val('fname')?{full_name:val('fname')}:{})}); tokens(d.tokens); L.me=d.user; S.step=d.user.has_profile?3:2},
  async profile(){await api('/profiles/me','PUT',{age:+val('age'), city:val('city'), area:val('area')||null, gender:val('gender'), room_status:val('room'), sleep_schedule:val('sleep'), cleanliness:val('clean'), smoking:val('smoke'), food_habit:val('food')}); S.step=3},
  async like(){await swipe('like')}, async skip(){await swipe('skip')},
  async open(v){L.mid=+v; L.msgs=[]},
  async send(){const body=val('msg'); if(body) await api(`/matches/${L.mid}/messages`,'POST',{body})},
  async consent(){const c=await api(`/matches/${L.mid}/phone-consent`,'PUT',{consent:true}); toast(c.phone_shared?'Phone: '+(c.phone||'not added'):'Waiting for them to agree')},
  async logout(){store.set('at',''); store.set('rt',''); location.reload()}
};
async function swipe(direction){
  const r = await api('/discovery/swipes','POST',{target_user_id:L.cards[0].user_id, direction});
  L.cards.shift(); if(r.matched) toast("It's a match! Open Chats.");
}
document.addEventListener('click', async e=>{
  const b = e.target.closest('[data-l],[data-a="tab"]'); if(!b) return;
  try{ if(b.dataset.l) await actions[b.dataset.l](b.dataset.v); if(S.step===3) await load(); else render(); }
  catch(err){toast(err.message)}
});
setInterval(async()=>{ if(S.step===3 && S.tab==='chats' && L.mid){try{L.msgs=await api(`/matches/${L.mid}/messages`); const m=$('#msgs'); if(m) m.innerHTML=bubbles()}catch(e){}} },4000);
if(store.get('at')){S.land=false; S.step=3; load().catch(e=>toast(e.message))}
