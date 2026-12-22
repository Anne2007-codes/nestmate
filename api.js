// Nestmate live API layer. Load AFTER app.js.
const API = (new URLSearchParams(location.search).get('api') || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const L = {
  cards: [], matches: [], msgs: [], rooms: [], providers: [], plans: [], flats: [],
  menu: [], split: null, agreement: null, mid: null, me: null, id: '',
  roomFilters: {area: '', max_rent: 20000, furnishing: '', tiffin_included: ''},
  discoverFilters: {area: '', mode: '', min_score: ''}, selectedProvider: null, selectedFlat: null,
};
const store = {get:k=>{try{return localStorage.getItem(k)}catch(e){return null}}, set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}}};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const val = id => document.getElementById(id)?.value.trim();
const photo = x => x ? (x.startsWith('http') ? x : API + x) : '';
const query = values => {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([k, v]) => { if (v !== '' && v != null) params.set(k, v); });
  return params.toString() ? '?' + params.toString() : '';
};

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
const field = (id,ph,type='text',value='') => `<div class="lab">${ph}</div><input id="${id}" type="${type}" value="${esc(value)}" style="background:#efeaff" aria-label="${ph}">`;
const sel = (id,label,opts,selected='') => `<div class="lab">${label}</div><select id="${id}">${opts.map(o=>`<option value="${o[0]}" ${selected===o[0]?'selected':''}>${o[1]}</option>`).join('')}</select>`;

signup = () => `<div class="card w" style="max-width:460px;margin:40px auto">${[
  `<h2>Sign in</h2><p>Use the demo phone <b>+91 99000 00001</b>.</p>${field('ident','Phone or email')}<p><button class="btn gr" data-l="otp">Send code</button></p>`,
  `<h2>Enter the 6-digit code</h2>${field('code','Code')}${field('fname','Full name (new accounts)')}<p><button class="btn gr" data-l="verify">Verify</button></p>`,
  `<h2>Your profile</h2>${field('age','Age','number')}${field('city','City')}${field('area','Area')}${sel('gender','Gender',[['female','Female'],['male','Male'],['non_binary','Non-binary'],['other','Other']])}${sel('room','Room',[['needs_room','Needs a room'],['has_room','Has a room']])}${sel('sleep','Sleep',[['early_bird','Early bird'],['night_owl','Night owl'],['flexible','Flexible']])}${sel('clean','Cleanliness',[['very_clean','Very clean'],['average','Average'],['relaxed','Relaxed']])}${sel('smoke','Smoking',[['never','Never'],['outside_only','Outside only'],['regularly','Regularly']])}${sel('food','Food',[['veg','Vegetarian'],['non_veg','Non-vegetarian'],['egg','Egg'],['jain','Jain']])}<p><button class="btn gr" data-l="profile">Start matching</button></p>`
][S.step]}</div>`;

const profileCard = p => `<div class="card w c4">${p.photos?.[0]?`<img class="pp" src="${esc(photo(p.photos[0].url))}" alt="${esc(p.full_name)}">`:''}<h3>${esc(p.full_name)}, ${esc(p.age)}</h3><p>${esc(p.area||p.city)} · ${esc(p.occupation)}</p><p>${esc(p.bio)}</p>${p.compatibility?.score!=null?`<span class="tag">${p.compatibility.score}% compatible</span>`:''}<p>${esc(p.tags?.food_habit||'')} · ${esc(p.tags?.sleep_schedule||'')}</p><button class="btn sm" data-a="tab" data-v="discover">View on Swipe</button></div>`;
const roomCard = r => `<div class="card w c4" style="padding:0">${r.photos?.[0]?`<img class="pp" style="height:145px" src="${esc(photo(r.photos[0].url))}" alt="${esc(r.title)}">`:''}<div style="padding:16px"><div class="row" style="justify-content:space-between"><b>${esc(r.title.replace(/^Demo room \d+: /,''))}</b><button class="chip" data-l="favorite" data-v="${r.id}" aria-label="Toggle shortlist">${r.is_favorite?'♥':'♡'}</button></div><p>${esc(r.area||r.city)} · ${inr(r.rent_per_person)}/mo per person</p><p>${esc(r.room_type.replace('_',' '))} · ${esc(r.furnishing.replace('_',' '))}</p>${r.tiffin_included?'<span class="tag">Tiffin included</span>':''}<p>${esc((r.amenities||[]).join(' · '))}</p></div></div>`;
const providerCard = (p, showMenu=true) => {
  const plan = L.plans.find(x=>x.provider_id===p.id);
  return `<div class="card w c4"><h3>${esc(p.business_name)}</h3><p>${esc((p.service_areas||[]).join(' · '))}, ${esc(p.city)}</p><p><b>${Number(p.rating_avg).toFixed(1)} ★</b> (${p.rating_count} ratings) · ${p.fssai_verified?'FSSAI verified':'verification pending'}</p><p>${plan?`${esc(plan.name)} · ${inr(plan.price_per_meal)} per meal`:'Menu and pricing available'}</p>${showMenu?`<button class="btn sm" data-l="menu" data-v="${p.id}">View weekly menu</button>`:''}</div>`;
};
const bubbles = () => L.msgs.map(m=>`<div class="b ${m.sender_id===L.me?.id?'me':''}">${esc(m.body)}</div>`).join('');
const menuHTML = () => !L.menu.length ? '<p>Select a provider to see this week’s menu.</p>' : `<div class="card c12"><h3>${esc(L.providers.find(p=>p.id===L.selectedProvider)?.business_name||'Weekly menu')}</h3>${L.menu.map(m=>`<div class="day"><span><b>${esc(m.menu_date)}</b> · ${esc(m.meal_type)} · ${esc(m.diet_type)}</span><b>${esc(m.title)}</b></div>`).join('')}</div>`;

V.home = () => {
  const featured = L.cards[0], room = L.rooms[0], provider = L.providers[0], flat = L.flats[0];
  return `<div class="card w c8"><h2>Hello, ${esc(L.me?.full_name||'there')} 👋</h2><p>Your Bengaluru demo is ready to explore.</p><div class="row"><span class="tag">${L.cards.length} student profiles</span><span class="tag">${L.matches.length} chats</span><span class="tag">${L.rooms.length} rooms</span><span class="tag">${L.providers.length} tiffin providers</span><span class="tag">${L.flats.length} flats</span></div></div>
  <div class="card g c4"><h3>Start exploring</h3>${['discover','chats','rooms','tiffin','flat'].map(x=>`<button class="chip" data-a="tab" data-v="${x}">${({discover:'Swipe',chats:'Chats',rooms:'Rooms',tiffin:'Tiffin',flat:'Flat'})[x]}</button>`).join('')}</div>
  <div class="card c12"><div class="row" style="justify-content:space-between"><h2>Recommended flatmates</h2><button class="btn sm" data-a="tab" data-v="discover">See all 25</button></div><div class="grid">${L.cards.slice(0,3).map(profileCard).join('')||'<p>Complete your profile to see recommendations.</p>'}</div></div>
  ${room?`<div class="card c12"><div class="row" style="justify-content:space-between"><h2>Featured room</h2><button class="btn sm" data-a="tab" data-v="rooms">Browse all rooms</button></div><div class="grid">${roomCard(room)}</div></div>`:''}
  ${provider?`<div class="card c12"><div class="row" style="justify-content:space-between"><h2>Recommended tiffin</h2><button class="btn sm" data-a="tab" data-v="tiffin">See menus and prices</button></div><div class="grid">${providerCard(provider,false)}</div></div>`:''}
  ${flat?`<div class="card c12"><div class="row" style="justify-content:space-between"><h2>Your featured flat</h2><button class="btn sm" data-a="tab" data-v="flat">Browse all flats</button></div><p>${esc(flat.name)} · ${esc(flat.city)} · ${inr(flat.monthly_rent)} rent + ${inr(flat.monthly_utilities)} utilities</p></div>`:''}`;
};
V.discover = () => `<div class="card c12"><h2>Swipe on student profiles</h2><div class="row">
  ${sel('discover-mode','Room status',[['','Any'],['needs_room','Needs a room'],['has_room','Has a room']],L.discoverFilters.mode)}
  ${field('discover-area','Locality (optional)','text',L.discoverFilters.area)}
  ${field('discover-score','Minimum match %','number',L.discoverFilters.min_score)}
  <button class="btn sm" data-l="discoverReset">Clear filters</button>
  </div></div>${L.cards.map(p=>`<div class="card w c4">${p.photos?.[0]?`<img class="pp" src="${esc(photo(p.photos[0].url))}" alt="${esc(p.full_name)}">`:''}<h2>${esc(p.full_name)}, ${esc(p.age)}</h2><p>${esc(p.area||p.city)} · ${esc(p.occupation)}</p><p>${esc(p.bio)}</p><p>${esc(p.tags?.sleep_schedule||'')} · ${esc(p.tags?.cleanliness||'')} · ${esc(p.tags?.food_habit||'')}</p>${p.compatibility?.score!=null?`<p><b>${p.compatibility.score}% match</b></p>`:''}<div class="act"><button class="round" data-l="skip" data-v="${p.user_id}" aria-label="Skip">✕</button><button class="round co" data-l="like" data-v="${p.user_id}" aria-label="Like">♥</button></div></div>`).join('')||'<div class="card c12"><h2>No profiles match these filters.</h2></div>'}`;
V.chats = () => !L.matches.length ? `<div class="card c12"><h2>No matches yet</h2><button class="btn" data-a="tab" data-v="discover">Go swiping</button></div>` : `<div class="card c4"><h3>Your ${L.matches.length} conversations</h3>${L.matches.map(m=>`<button class="chip ${m.id===L.mid?'on':''}" data-l="open" data-v="${m.id}">${esc(m.other_user.full_name)} · ${m.compatibility_score||''}%</button>`).join('')}</div><div class="card w c8"><div class="msgs" id="msgs">${bubbles()}</div><div class="row" style="flex-wrap:nowrap"><input type="text" id="msg" placeholder="Type something" style="background:#efeaff" aria-label="Message"><button class="btn gr sm" data-l="send">Send</button><button class="btn sm k" data-l="consent">Share number</button></div></div>`;
V.rooms = () => `<div class="card c12"><div class="row"><b>Filter rooms</b>${sel('room-furnishing','Furnishing',[['','Any'],['furnished','Furnished'],['semi_furnished','Semi-furnished'],['unfurnished','Unfurnished']],L.roomFilters.furnishing)}${sel('room-tiffin','Tiffin',[['','Any'],['true','Included'],['false','Not included']],L.roomFilters.tiffin_included)}<label>Area ${field('room-area','e.g. HSR Layout','text',L.roomFilters.area)}</label><label>Max rent ₹<input id="room-max" type="number" min="1" value="${L.roomFilters.max_rent}"></label><button class="btn sm" data-l="roomsReset">Clear filters</button><button class="btn sm w" data-a="toast" data-v="Room posting opens after ID verification">Post a room</button></div><p>${L.rooms.length} rooms shown</p></div>${L.rooms.map(roomCard).join('')||'<div class="card c12">No rooms match those filters.</div>'}`;
V.tiffin = () => `<div class="card c12"><h2>Student tiffin providers</h2><p>Browse local menus, meal prices, ratings and verified kitchens.</p><div class="row"><span class="tag">${L.providers.length} providers</span><span class="tag">${L.plans.length} meal plans</span></div></div>${L.providers.map(providerCard).join('')||'<div class="card c12">No tiffin providers found.</div>'}${menuHTML()}`;
V.flat = () => `<div class="card c12"><h2>Flats and rent splits</h2><p>Explore student homes, members, rent, utilities and shared agreements.</p><span class="tag">${L.flats.length} flats</span>${L.split?`<div class="day"><b>Rent split · ${inr(L.split.total_monthly)}/month</b><span>${L.split.shares.map(x=>`${esc(x.name)} ${inr(x.total_monthly)}`).join(' · ')}</span></div>`:''}${L.agreement?`<div class="day"><b>Roommate agreement · ${L.agreement.is_fully_signed?'fully signed':'ready to review'}</b><span>${esc(L.agreement.rules.join(' · '))}</span></div>`:''}</div>${L.flats.map(f=>`<div class="card w c4"><h3>${esc(f.name)}</h3><p>${esc(f.address||f.city||'Bengaluru')}</p><p>Rent ${inr(f.monthly_rent)} · utilities ${inr(f.monthly_utilities)} · deposit ${inr(f.deposit)}</p><p>${f.members.map(m=>esc(m.full_name)).join(' · ')}</p><div class="row"><button class="btn sm" data-l="flatSplit" data-v="${f.id}">Calculate split</button><button class="btn sm w" data-l="flatAgreement" data-v="${f.id}">Agreement</button></div></div>`).join('')||'<div class="card c12">No flats found.</div>'}`;

async function load(){
  L.me = L.me || await api('/users/me');
  if(S.tab==='home'||S.tab==='discover') {
    const filters = S.tab==='discover' ? L.discoverFilters : {};
    L.cards = (await api('/discovery'+query({...filters,limit:25}))).items;
  }
  if(S.tab==='home'||S.tab==='rooms') L.rooms = (await api('/listings'+query({city:'Bengaluru',limit:20,...(S.tab==='rooms'?L.roomFilters:{})}))).items;
  if(S.tab==='home'||S.tab==='tiffin') {
    L.providers = (await api('/tiffin/providers?city=Bengaluru&limit=20')).items;
    L.plans = await api('/tiffin/plans?city=Bengaluru');
  }
  if(S.tab==='home'||S.tab==='flat') L.flats = await api('/flats');
  if(S.tab==='home'||S.tab==='chats') L.matches = await api('/matches');
  if(S.tab==='chats'){
    L.mid = L.mid || L.matches[0]?.id || null;
    if(L.mid) L.msgs = await api(`/matches/${L.mid}/messages`);
  }
  render();
}

const actions = {
  async otp(){L.id=val('ident'); const d=await api('/auth/request-otp','POST',{identifier:L.id}); S.step=1; setTimeout(()=>{const c=document.getElementById('code'); if(c&&d.debug_otp) c.value=d.debug_otp},0)},
  async verify(){const d=await api('/auth/verify-otp','POST',{identifier:L.id, code:val('code'), ...(val('fname')?{full_name:val('fname')}:{})}); tokens(d.tokens); L.me=d.user; S.step=d.user.has_profile?3:2; S.tab='home'},
  async profile(){await api('/profiles/me','PUT',{age:+val('age'), city:val('city'), area:val('area')||null, gender:val('gender'), room_status:val('room'), sleep_schedule:val('sleep'), cleanliness:val('clean'), smoking:val('smoke'), food_habit:val('food')}); S.step=3; S.tab='home'},
  async like(v){await swipe('like',v)}, async skip(v){await swipe('skip',v)},
  async open(v){L.mid=+v; L.msgs=await api(`/matches/${L.mid}/messages`)},
  async send(){const body=val('msg'); if(body){await api(`/matches/${L.mid}/messages`,'POST',{body}); L.msgs=await api(`/matches/${L.mid}/messages`)}},
  async consent(){const c=await api(`/matches/${L.mid}/phone-consent`,'PUT',{consent:true}); toast(c.phone_shared?'Phone: '+(c.phone||'not added'):'Waiting for them to agree')},
  async favorite(v){const r=L.rooms.find(x=>x.id===+v); await api(`/listings/${v}/favorite`,r?.is_favorite?'DELETE':'PUT'); if(r) r.is_favorite=!r.is_favorite},
  async menu(v){L.selectedProvider=+v; const localDate=d=>{const x=new Date(d.getTime()-d.getTimezoneOffset()*60000);return x.toISOString().slice(0,10)}; const start=localDate(new Date()); const end=localDate(new Date(Date.now()+6*86400000)); L.menu=(await api(`/tiffin/providers/${v}/menu`+query({start,end}))).items},
  async flatSplit(v){L.selectedFlat=+v; L.split=await api(`/flats/${v}/rent-split`); L.agreement=null},
  async flatAgreement(v){L.selectedFlat=+v; L.agreement=await api(`/flats/${v}/agreement`); L.split=null},
  async discoverReset(){L.discoverFilters={area:'',mode:'',min_score:''}},
  async roomsReset(){L.roomFilters={area:'',max_rent:20000,furnishing:'',tiffin_included:''}},
  async logout(){store.set('at',''); store.set('rt',''); location.reload()}
};
async function swipe(direction, targetId){
  const id=targetId||L.cards[0]?.user_id;
  if(!id) return;
  const r = await api('/discovery/swipes','POST',{target_user_id:+id, direction});
  L.cards = L.cards.filter(p=>p.user_id!==+id);
  if(r.matched) toast("It's a match! Open Chats.");
}
document.addEventListener('click', async e=>{
  const b = e.target.closest('[data-l],[data-a="tab"]'); if(!b) return;
  try{
    if(b.dataset.l) await actions[b.dataset.l](b.dataset.v);
    if(b.dataset.a==='tab') S.tab=b.dataset.v;
    if(S.step===3) await load(); else render();
  } catch(err){toast(err.message)}
});
document.addEventListener('change', async e=>{
  const id=e.target.id;
  try {
    if(id==='discover-mode') L.discoverFilters.mode=e.target.value;
    else if(id==='discover-area') L.discoverFilters.area=e.target.value.trim();
    else if(id==='discover-score') L.discoverFilters.min_score=e.target.value;
    else if(id==='room-furnishing') L.roomFilters.furnishing=e.target.value;
    else if(id==='room-tiffin') L.roomFilters.tiffin_included=e.target.value;
    else if(id==='room-area') L.roomFilters.area=e.target.value.trim();
    else if(id==='room-max') L.roomFilters.max_rent=e.target.value;
    else return;
    await load();
  } catch(err){toast(err.message)}
});
setInterval(async()=>{ if(S.step===3 && S.tab==='chats' && L.mid){try{L.msgs=await api(`/matches/${L.mid}/messages`); const m=$('#msgs'); if(m) m.innerHTML=bubbles()}catch(e){}} },4000);
if(store.get('at')){S.land=false; S.step=3; load().catch(e=>toast(e.message))}
