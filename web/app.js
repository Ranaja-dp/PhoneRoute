
let maplibregl = null;

const $ = (id) => document.getElementById(id);
const state = { token: localStorage.getItem('phoneroute_token'), sessions: [], pendingDevices: [], selected: null, map: null, deviceMarker: null, destinationMarker: null, draftMarker: null, socket: null, shareToken: null, publicMode: false, shareUrl: null, mapReady: false, follow: true, toastTimer: null };
const OSM_STYLE = {
  version: 8,
  sources: {
    osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, attribution: '© OpenStreetMap contributors', maxzoom: 19 }
  },
  layers: [{ id: 'osm', type: 'raster', source: 'osm', minzoom: 0, maxzoom: 22 }]
};

function toast(message) {
  const el = $('toast'); el.textContent = message; el.classList.add('visible');
  clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => el.classList.remove('visible'), 2600);
}
function escapeHtml(value='') { return String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function timeShort(value) { if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? '—' : d.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'}); }
function dateShort(value) { if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString([], {day:'2-digit', month:'short', year:'numeric'}); }
function lastAgo(value) {
  if (!value) return 'Awaiting GPS signal';
  const sec = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (sec < 8) return 'Just updated';
  if (sec < 60) return `Updated ${sec}s ago`;
  if (sec < 3600) return `Updated ${Math.floor(sec/60)}m ago`;
  return `Updated ${Math.floor(sec/3600)}h ago`;
}
function api(path, options={}) {
  const headers = {'Content-Type':'application/json', ...(options.headers || {})};
  if (state.token && !options.public) headers.Authorization = `Bearer ${state.token}`;
  return fetch(path, {...options, headers}).then(async r => {
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
    return data;
  });
}
function showLogin() { $('loginView').classList.remove('hidden'); $('appView').classList.add('hidden'); }
function showApp() { $('loginView').classList.add('hidden'); $('appView').classList.remove('hidden'); requestAnimationFrame(()=>requestAnimationFrame(()=>state.map?.resize())); }
function setChip(status, position) {
  let label = status || 'awaiting_device';
  const stale = position?.recorded_at && Date.now() - new Date(position.recorded_at).getTime() > 90000;
  if (label === 'active' && stale) label = 'signal_delayed';
  const chip = $('statusChip'); chip.classList.remove('waiting','ended');
  if (label === 'active' || label === 'arrived') {
    $('statusText').textContent = label === 'arrived' ? 'ARRIVED' : (stale ? 'SIGNAL DELAYED' : 'LIVE TRACKING');
    $('connectionLabel').textContent = stale ? 'DEVICE SIGNAL DELAYED' : 'SYSTEM ONLINE';
  } else if (label === 'ready' || label === 'awaiting_device') {
    chip.classList.add('waiting'); $('statusText').textContent = label === 'ready' ? 'PAIRED · NOT STARTED' : 'AWAITING DEVICE';
    $('connectionLabel').textContent = 'AWAITING DEVICE CONNECTION';
  } else {
    chip.classList.add('ended'); $('statusText').textContent = 'SESSION ENDED'; $('connectionLabel').textContent = 'SESSION CLOSED';
  }
}
async function initMap() {
  try {
    const mapModule = await import('https://unpkg.com/maplibre-gl@6.20.0/dist/maplibre-gl.mjs');
    maplibregl = mapModule.default || mapModule;
    state.map = new maplibregl.Map({container:'map', style:OSM_STYLE, center:[75.7804,11.2588], zoom:12, attributionControl:true, pitchWithRotate:false});
    state.map.addControl(new maplibregl.NavigationControl({showCompass:false}), 'top-right');
    state.map.on('load', () => {
      state.mapReady = true;
      state.map.addSource('travelled', {type:'geojson', data:{type:'Feature', geometry:{type:'LineString',coordinates:[]}}});
      state.map.addLayer({id:'travelled-line',type:'line',source:'travelled',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#56a6ff','line-width':4,'line-opacity':0.9}});
      if (state.selected) renderMap(state.selected, state.history || []);
    });
    state.map.on('dragstart', () => { state.follow = false; });
    state.map.on('click', e => {
      if (state.publicMode) return;
      const lat = e.lngLat.lat.toFixed(6), lon = e.lngLat.lng.toFixed(6);
      $('destinationLat').value = lat; $('destinationLon').value = lon;
      const node = document.createElement('div'); node.className='destination-marker';
      if (state.draftMarker) state.draftMarker.remove();
      state.draftMarker = new maplibregl.Marker({element:node, anchor:'center'}).setLngLat([Number(lon),Number(lat)]).addTo(state.map);
      $('mapHint').classList.add('hidden');
      toast('Destination point selected');
    });
  } catch (e) { console.error(e); toast('Map library could not load. Check your internet connection.'); }
}
function makeDeviceMarker() {
  const el = document.createElement('div'); el.className='device-marker'; el.innerHTML='<span>⌖</span>';
  return new maplibregl.Marker({element:el, anchor:'bottom'});
}
function makeDestinationMarker() {
  const el = document.createElement('div'); el.className='destination-marker';
  return new maplibregl.Marker({element:el, anchor:'center'});
}
function renderMap(session, history=[]) {
  if (!state.mapReady || !state.map || !session) return;
  const coords = history.filter(p => Number.isFinite(Number(p.latitude)) && Number.isFinite(Number(p.longitude))).map(p => [Number(p.longitude),Number(p.latitude)]);
  const last = session.last_position;
  if (coords.length === 0 && last) coords.push([Number(last.longitude),Number(last.latitude)]);
  state.map.getSource('travelled')?.setData({type:'Feature',geometry:{type:'LineString',coordinates:coords.length>1?coords:[]} });
  if (last && Number.isFinite(Number(last.latitude)) && Number.isFinite(Number(last.longitude))) {
    if (!state.deviceMarker) state.deviceMarker = makeDeviceMarker();
    state.deviceMarker.setLngLat([Number(last.longitude),Number(last.latitude)]).addTo(state.map);
  } else if (state.deviceMarker) { state.deviceMarker.remove(); state.deviceMarker = null; }
  if (session.destination_lat !== null && session.destination_lon !== null && session.destination_lat !== undefined) {
    if (!state.destinationMarker) state.destinationMarker = makeDestinationMarker();
    state.destinationMarker.setLngLat([Number(session.destination_lon),Number(session.destination_lat)]).addTo(state.map);
  } else if (state.destinationMarker) { state.destinationMarker.remove(); state.destinationMarker = null; }
  if (!state.follow) return;
  const bounds = new maplibregl.LngLatBounds();
  if (last) bounds.extend([Number(last.longitude),Number(last.latitude)]);
  if (session.destination_lat !== null && session.destination_lon !== null) bounds.extend([Number(session.destination_lon),Number(session.destination_lat)]);
  if (!bounds.isEmpty()) state.map.fitBounds(bounds, {padding:{top:70,bottom:70,left:70,right:70}, maxZoom:15, duration:700});
  else if (coords.length) state.map.easeTo({center:coords[coords.length-1], zoom:15, duration:500});
}
function haversineKm(lat1, lon1, lat2, lon2) {
  const r=6371, toRad=v=>v*Math.PI/180, dLat=toRad(lat2-lat1), dLon=toRad(lon2-lon1);
  const a=Math.sin(dLat/2)**2+Math.cos(toRad(lat1))*Math.cos(toRad(lat2))*Math.sin(dLon/2)**2;
  return 2*r*Math.asin(Math.sqrt(a));
}
function renderTelemetry(session) {
  const p = session.last_position;
  setChip(session.status, p);
  $('mapTitle').textContent = session.name || 'Delivery session';
  $('mapSubtitle').textContent = session.destination_label ? `Destination · ${session.destination_label}` : 'Live device location · destination not configured';
  $('sessionId').textContent = `SESSION / ${session.id}`;
  $('deviceName').textContent = session.device_name || 'Android tracking device';
  $('deviceStatus').textContent = p ? lastAgo(p.recorded_at) : (session.status === 'ready' ? 'Paired · waiting for tracking to start' : 'Waiting for phone pairing');
  $('devicePulse').classList.toggle('live', !!p && Date.now()-new Date(p.recorded_at).getTime()<90000 && session.status!=='ended');
  $('telemetryAccuracy').textContent = p?.accuracy != null ? `±${Math.round(p.accuracy)} m` : '—';
  $('telemetryBattery').textContent = p?.battery != null ? `${p.battery}%` : '—';
  $('telemetryStarted').textContent = session.started_at ? timeShort(session.started_at) : 'Not started';
  $('telemetryRadius').textContent = `${session.arrival_radius_m || 120} m`;
  $('destinationName').textContent = session.destination_label || 'Not configured';
  $('destinationCoordinates').textContent = session.destination_lat != null ? `${Number(session.destination_lat).toFixed(5)}, ${Number(session.destination_lon).toFixed(5)}` : 'No destination coordinates';
  $('speedValue').innerHTML = `${p?.speed != null ? (Number(p.speed)*3.6).toFixed(1) : '—'} <small>km/h</small>`;
  $('speedNote').textContent = p?.speed != null ? 'GPS speed estimate' : 'Awaiting GPS signal';
  if (p && session.destination_lat != null) {
    const km = haversineKm(Number(p.latitude),Number(p.longitude),Number(session.destination_lat),Number(session.destination_lon));
    $('distanceValue').innerHTML = `${km.toFixed(2)} <small>km</small>`;
    $('destinationNote').textContent = km*1000 <= (session.arrival_radius_m||120) ? 'Within arrival radius' : 'Straight-line distance';
  } else { $('distanceValue').innerHTML='— <small>km</small>'; $('destinationNote').textContent='No destination set'; }
  $('batteryValue').innerHTML = `${p?.battery ?? '—'} <small>%</small>`;
  $('batteryBar').style.width = `${Math.max(0,Math.min(100,p?.battery ?? 0))}%`;
  $('updatedValue').textContent = p ? timeShort(p.recorded_at) : '—';
  $('accuracyValue').textContent = p?.accuracy != null ? `Accuracy ±${Math.round(p.accuracy)} m` : 'GPS accuracy unavailable';
  $('emptyInspector').classList.add('hidden'); $('inspectorContent').classList.remove('hidden');
  $('endButton').classList.toggle('hidden', session.status === 'ended' || state.publicMode);
  const shareUrl = state.shareUrl || localStorage.getItem(`phoneroute_share_${session.id}`);
  $('shareUrlText').textContent = shareUrl || 'Share link is available in the session creation dialog';
  $('copyShareButton').disabled = !shareUrl;
  $('generateShareButton').disabled = session.status === 'ended';
  if (session.status === 'ended') $('deviceStatus').textContent = 'Session ended';
}
function renderFeed(history=[]) {
  const feed = $('feed');
  const latest = [...history].slice(-5).reverse();
  if (!latest.length) { feed.innerHTML='<div class="feed-empty">No location points received yet.</div>'; return; }
  feed.innerHTML = latest.map(p => `<div class="feed-row"><i class="feed-dot"></i><div><strong>${Number(p.latitude).toFixed(5)}, ${Number(p.longitude).toFixed(5)}</strong><span>${escapeHtml(timeShort(p.recorded_at))} · ±${p.accuracy==null?'—':Math.round(p.accuracy)} m${p.battery==null?'':` · ${p.battery}% battery`}</span></div></div>`).join('');
}
function renderSessions() {
  const list = $('sessionList'); $('sessionCount').textContent=String(state.sessions.length).padStart(2,'0');
  if (!state.sessions.length) { list.innerHTML='<div class="empty-state">No delivery sessions yet.<br/>Create one to get started.</div>'; return; }
  list.innerHTML = state.sessions.map(s => {
    const status = s.status || 'awaiting_device';
    const statusLabel = status==='active'?'LIVE':status==='arrived'?'ARRIVED':status==='ended'?'ENDED':status==='ready'?'PAIRED':'WAITING';
    return `<div class="session-item ${state.selected?.id===s.id?'selected':''}" data-id="${escapeHtml(s.id)}"><div class="session-item-top"><strong>${escapeHtml(s.name)}</strong><span class="mini-status ${status==='ended'?'ended':(['ready','awaiting_device'].includes(status)?'waiting':'')}">${statusLabel}</span></div><div class="session-meta"><span>${escapeHtml(dateShort(s.created_at))}</span><span>${s.last_position ? escapeHtml(timeShort(s.last_position.recorded_at)) : 'NO SIGNAL'}</span></div></div>`;
  }).join('');
  list.querySelectorAll('.session-item').forEach(el => el.addEventListener('click', () => selectSession(el.dataset.id)));
}
function renderPendingDevices() {
  const list = $('pendingDeviceList');
  if (!list) return;
  if (!state.pendingDevices.length) {
    list.innerHTML = '<div class="empty-state">Open PhoneRoute on an Android phone to discover it here.</div>';
    return;
  }
  const canAssign = !!state.selected && state.selected.status !== 'ended' && !state.selected.device_name;
  list.innerHTML = state.pendingDevices.map(device => {
    const isPending = device.kind === 'pending';
    const deviceId = escapeHtml(device.id);
    return `
      <div class="pending-device-card">
        <div class="pending-device-head"><strong>${escapeHtml(device.device_name)}</strong><span>${isPending ? 'NEW PHONE' : 'SAVED DEVICE'}</span></div>
        <div class="pending-device-meta">${isPending ? 'Waiting for owner approval' : 'Previously approved'} · ${escapeHtml(timeShort(device.last_seen))}</div>
        <button class="button button-secondary pending-assign" data-device-kind="${isPending ? 'pending' : 'existing'}" data-device-id="${deviceId}" ${canAssign ? '' : 'disabled'}>${isPending ? 'Approve & assign' : 'Assign existing phone'}</button>
      </div>`;
  }).join('');
}
async function refreshPendingDevices() {
  if (!state.token || state.publicMode) return;
  const [pending, saved] = await Promise.all([
    api('/api/device-enrollments/pending'),
    api('/api/devices/available')
  ]);
  state.pendingDevices = [
    ...pending.map(device => ({...device,kind:'pending'})),
    ...saved.map(device => ({...device,kind:'existing'}))
  ];
  renderPendingDevices();
}
async function assignPendingDevice(deviceId, kind='pending') {
  if (!state.selected) { toast('Select or create a delivery first'); return; }
  if (state.selected.status === 'ended' || state.selected.device_name) {
    toast('Select a delivery that is waiting for a phone');
    return;
  }
  const sessionId = state.selected.id;
  const pending = kind === 'pending';
  const endpoint = pending ? 'assign-device' : 'assign-existing-device';
  const payload = pending ? {enrollment_id:deviceId} : {device_id:deviceId};
  try {
    await api(`/api/sessions/${encodeURIComponent(sessionId)}/${endpoint}`, {
      method: 'POST', body: JSON.stringify(payload)
    });
    toast(pending ? 'Phone approved and assigned · start sharing on Android' : 'Saved phone assigned · start sharing on Android');
    await refreshPendingDevices();
    await refreshSessions();
    await selectSession(sessionId);
  } catch (e) { toast(e.message); }
}
async function refreshSessions() {
  state.sessions = await api('/api/sessions'); renderSessions();
  if (state.selected) {
    const fresh = state.sessions.find(s => s.id===state.selected.id);
    if (fresh) { state.selected = {...state.selected,...fresh}; renderTelemetry(state.selected); }
  }
}
function closeSocket() { clearInterval(state.pingTimer); if (state.socket) { state.socket.onclose=null; state.socket.close(); state.socket=null; } }
function connectSocket(sessionId, token) {
  closeSocket();
  const scheme = location.protocol==='https:'?'wss':'ws';
  const ws = new WebSocket(`${scheme}://${location.host}/ws/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(token)}`);
  state.socket=ws;
  ws.onopen=()=>{ if (state.socket===ws) { $('connectionLabel').textContent='LIVE CHANNEL CONNECTED'; state.pingTimer=setInterval(()=>{if(ws.readyState===WebSocket.OPEN)ws.send('ping')},25000); } };
  ws.onmessage=async event=>{
    try {
      const msg=JSON.parse(event.data);
      if (msg.type==='position' && state.selected?.id===sessionId) {
        state.selected.status=msg.status; state.selected.last_position=msg.position;
        state.history=state.history||[]; state.history.push(msg.position); if(state.history.length>5000)state.history=state.history.slice(-5000);
        renderTelemetry(state.selected); renderMap(state.selected,state.history); renderFeed(state.history);
        const match=state.sessions.find(s=>s.id===sessionId); if(match){match.status=msg.status;match.last_position=msg.position;renderSessions();}
        if(msg.status==='arrived') toast('Destination reached · arrival radius entered');
      } else if(msg.type==='share_revoked') {
        if(state.publicMode){
          closeSocket(); $('mapTitle').textContent='Share link revoked';
          $('mapSubtitle').textContent='The session owner has replaced this private link.';
          if(state.deviceMarker){state.deviceMarker.remove();state.deviceMarker=null;}
          if(state.destinationMarker){state.destinationMarker.remove();state.destinationMarker=null;}
          state.map?.getSource('travelled')?.setData({type:'Feature',geometry:{type:'LineString',coordinates:[]}});
          $('feed').innerHTML='<div class="feed-empty">This share link is no longer active.</div>'; setChip('ended');
        } else { toast('Share link refreshed · previous viewers disconnected'); }
      } else if(msg.type==='status' && msg.status==='ended') {
        if(state.selected?.id===sessionId){
          state.selected.status='ended';
          if(state.publicMode){
            $('mapTitle').textContent='Delivery session ended';
            $('mapSubtitle').textContent='The session owner has closed this private tracking link.';
            if(state.deviceMarker){state.deviceMarker.remove();state.deviceMarker=null;}
            if(state.destinationMarker){state.destinationMarker.remove();state.destinationMarker=null;}
            state.map?.getSource('travelled')?.setData({type:'Feature',geometry:{type:'LineString',coordinates:[]}});
            $('feed').innerHTML='<div class="feed-empty">This tracking session has ended.</div>';
          } else { renderTelemetry(state.selected); }
          if(state.publicMode) closeSocket();
          setChip('ended');toast('Tracking session ended');
        }
        if(!state.publicMode) refreshSessions().catch(()=>{});
      }
    } catch(e){console.warn('Invalid live update',e)}
  };
  ws.onclose=()=>{if(state.socket===ws){clearInterval(state.pingTimer);$('connectionLabel').textContent='LIVE CHANNEL RECONNECTING';if(!state.publicMode&&state.token)setTimeout(()=>{if(state.selected?.id===sessionId)connectSocket(sessionId,state.token)},4500);else if(state.publicMode&&state.shareToken)setTimeout(()=>{if(state.selected?.id===sessionId)connectSocket(sessionId,state.shareToken)},4500);}};
}
async function selectSession(id) {
  try {
    const [session, history] = await Promise.all([api(`/api/sessions/${encodeURIComponent(id)}`),api(`/api/sessions/${encodeURIComponent(id)}/history?limit=1500`)]);
    state.selected=session; state.history=history; state.follow=true; state.shareUrl=localStorage.getItem(`phoneroute_share_${id}`)||null;
    if(state.draftMarker){state.draftMarker.remove();state.draftMarker=null;}
    renderSessions(); renderTelemetry(session); renderMap(session,history); renderFeed(history); renderPendingDevices();
    $('mapEyebrow').textContent='LIVE TRACKING / SESSION DETAIL';
    if(state.token) connectSocket(id,state.token);
  } catch(e){toast(e.message)}
}
async function login(username,password) {
  const data=await api('/api/auth/login',{method:'POST',body:JSON.stringify({username,password}),public:true});
  state.token=data.access_token; localStorage.setItem('phoneroute_token',state.token); showApp(); await refreshSessions(); await refreshPendingDevices();
  if(state.sessions.length) await selectSession(state.sessions[0].id);
  $('serverLabel').textContent=location.host.toUpperCase();
}
function openCreateModal(){ $('createError').textContent=''; $('createModal').classList.remove('hidden'); }
function closeCreateModal(){ $('createModal').classList.add('hidden'); $('mapHint').classList.remove('hidden'); }
async function createSession(event) {
  event.preventDefault(); $('createError').textContent='';
  const latRaw=$('destinationLat').value.trim(), lonRaw=$('destinationLon').value.trim();
  const lat=latRaw===''?null:Number(latRaw), lon=lonRaw===''?null:Number(lonRaw);
  if ((lat===null)!==(lon===null) || (lat!==null && (!Number.isFinite(lat)||!Number.isFinite(lon)||lat < -90||lat>90||lon < -180||lon>180))) { $('createError').textContent='Enter valid latitude and longitude, or select a point on the map.'; return; }
  try {
    const created=await api('/api/sessions',{method:'POST',body:JSON.stringify({name:$('sessionName').value.trim(),destination_label:$('destinationLabel').value.trim()||null,destination_lat:lat,destination_lon:lon,arrival_radius_m:120})});
    state.shareUrl=created.share_url; localStorage.setItem(`phoneroute_share_${created.id}`,created.share_url);
    $('createdShareUrl').textContent=created.share_url;
    closeCreateModal(); $('pairModal').classList.remove('hidden');
    $('destinationLat').value='';$('destinationLon').value='';$('destinationLabel').value='';
    await refreshSessions(); await selectSession(created.id);
    toast('Delivery created · waiting for an Android phone');
  } catch(e){$('createError').textContent=e.message;}
}
async function endSession() {
  if(!state.selected || !confirm('End this tracking session? The Android app will stop accepting location updates.')) return;
  try { await api(`/api/sessions/${encodeURIComponent(state.selected.id)}/end`,{method:'POST'}); state.selected.status='ended'; renderTelemetry(state.selected); closeSocket(); await refreshSessions(); toast('Session ended'); }
  catch(e){toast(e.message)}
}
async function copyText(text) { if(!text)return; try{await navigator.clipboard.writeText(text);toast('Copied to clipboard')}catch{toast('Clipboard access unavailable — select and copy the text')} }
function setupEvents() {
  $('loginForm').addEventListener('submit',async e=>{e.preventDefault();$('loginError').textContent='';try{await login($('username').value.trim(),$('password').value)}catch(err){$('loginError').textContent=err.message}});
  $('logoutButton').addEventListener('click',()=>{localStorage.removeItem('phoneroute_token');state.token=null;state.selected=null;closeSocket();showLogin()});
  $('newSessionButton').addEventListener('click',openCreateModal);$('closeModal').addEventListener('click',closeCreateModal);
  $('createForm').addEventListener('submit',createSession);$('closePairModal').addEventListener('click',()=>$('pairModal').classList.add('hidden'));
  $('pendingDeviceList').addEventListener('click',e=>{const button=e.target.closest('[data-device-id]');if(button&&!button.disabled)assignPendingDevice(button.dataset.deviceId,button.dataset.deviceKind);});
  $('copyCreatedShare').addEventListener('click',()=>copyText($('createdShareUrl').textContent));
  $('copyShareButton').addEventListener('click',()=>copyText(state.shareUrl||localStorage.getItem(`phoneroute_share_${state.selected?.id}`)));
  $('generateShareButton').addEventListener('click',async()=>{if(!state.selected)return;try{const result=await api(`/api/sessions/${encodeURIComponent(state.selected.id)}/share-link`,{method:'POST'});state.shareUrl=result.share_url;localStorage.setItem(`phoneroute_share_${state.selected.id}`,result.share_url);$('shareUrlText').textContent=result.share_url;$('copyShareButton').disabled=false;toast('A new private share link was generated; the previous link is revoked.');}catch(e){toast(e.message)}});
  $('centerButton').addEventListener('click',()=>{state.follow=true;if(state.selected)renderMap(state.selected,state.history||[])});
  $('endButton').addEventListener('click',endSession);
}
async function startPublicMode(shareToken) {
  showApp();
  state.publicMode=true;state.shareToken=shareToken; $('ownerSidebar').classList.add('hidden');$('inspector').classList.add('hidden');
  $('mapEyebrow').textContent='PRIVATE SHARE / LIVE VIEW'; document.querySelector('.topbar-center')?.classList.add('hidden');$('logoutButton').classList.add('hidden');
  try {
    const data=await api(`/api/public/${encodeURIComponent(shareToken)}`,{public:true});
    state.selected=data;state.history=data.history||[];state.shareUrl=null;
    renderTelemetry(data);renderMap(data,state.history);renderFeed(state.history);
    $('mapTitle').textContent=data.name;$('mapSubtitle').textContent='Read-only live tracking · shared by the session owner';
    $('mapEyebrow').textContent='PRIVATE SHARE / LIVE VIEW';
    connectSocket(data.id,shareToken);
  } catch(e){$('mapTitle').textContent='Tracking link unavailable';$('mapSubtitle').textContent=e.message;setChip('ended');}
}
function tickClock(){ $('clock').textContent=new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}); }

setupEvents(); initMap(); setInterval(tickClock,1000);tickClock();
const params=new URLSearchParams(location.search);
if(params.has('share')) startPublicMode(params.get('share'));
else if(state.token){
  showApp();
  refreshSessions().then(async()=>{
    await refreshPendingDevices();
    if(state.sessions.length) await selectSession(state.sessions[0].id);
  }).catch(()=>{localStorage.removeItem('phoneroute_token');state.token=null;showLogin()});
  setInterval(()=>{if(state.token&&!state.publicMode)refreshPendingDevices().catch(()=>{})},7000);
} else showLogin();

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]