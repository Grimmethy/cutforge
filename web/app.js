'use strict';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function api(path, body) {
  const init = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetch(path, init);
  let j = null; try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) throw new Error((j && j.error) || r.statusText || 'HTTP ' + r.status);
  return j;
}
const say = t => { $('msg').textContent = t || ''; };
let TL = null, MOTIONS = [];

async function init() {
  const p = await api('/api/presets'); MOTIONS = p._motions; delete p._motions;
  $('preset').innerHTML = Object.entries(p).map(([k, v]) => `<option value="${esc(k)}">${esc(v.label)}</option>`).join('');
  try {
    const list = await api('/api/storyforge/stories');
    $('story').innerHTML = list.map(s => `<option value="${esc(s.id)}">${esc(s.title)}</option>`).join('');
    await pickStory();
  } catch (e) { say(e.message); }
  outputs(); about();
}
async function pickStory() {
  const s = await api('/api/storyforge/story?story=' + encodeURIComponent($('story').value));
  $('cast').innerHTML = Object.keys(s.casts).map(c => `<option>${esc(c)}</option>`).join('');
  $('slug').value = s.id;
}
$('story').onchange = () => pickStory().catch(e => say(e.message));
$('load').onclick = async () => {
  say('loading…');
  try {
    const inc = $('incRendered').checked ? 'approved,rendered' : 'approved';
    TL = await api(`/api/storyforge/timeline?story=${encodeURIComponent($('story').value)}&cast=${encodeURIComponent($('cast').value)}&include=${inc}`);
    $('xf').value = TL.crossfade_s; renderTable(); say('');
  } catch (e) { say(e.message); }
};
function renderTable() {
  $('skipped').textContent = TL.skipped.length ? `Left out (${TL.skipped.length}): ` + TL.skipped.map(s => `${s.id} [${s.reason}]`).join(', ') : '';
  $('tl').innerHTML = '<tr><th></th><th>Shot</th><th>Seconds</th><th>Camera move</th><th>Overlay text</th><th>Review</th><th>Use</th></tr>' + TL.shots.map((s, i) => `
    <tr data-i="${i}"><td>${s.preview_url ? `<img loading="lazy" src="${esc(s.preview_url)}">` : ''}</td><td>${esc(s.id)}</td>
    <td><input type="number" step="0.1" min="0.2" value="${s.duration_s}" data-f="duration_s"></td>
    <td><select data-f="motion">${MOTIONS.map(m => `<option ${m === s.motion ? 'selected' : ''}>${m}</option>`).join('')}</select></td>
    <td><input type="text" value="${esc(s.overlay ? s.overlay.text : '')}" data-f="overlay" placeholder="(none)"></td>
    <td class="muted">${esc(s.status || '')}</td><td><input type="checkbox" checked data-f="use"></td></tr>`).join('');
  document.querySelectorAll('#tl [data-f]').forEach(el => el.onchange = () => {
    const i = +el.closest('tr').dataset.i, s = TL.shots[i], f = el.dataset.f;
    if (f === 'duration_s') s.duration_s = +el.value || s.duration_s;
    else if (f === 'motion') s.motion = el.value;
    else if (f === 'overlay') s.overlay = el.value.trim() ? {text: el.value.trim(), from_s: 0, to_s: Math.min(1.6, s.duration_s), position: 'top_left'} : null;
    else if (f === 'use') { s._off = !el.checked; el.closest('tr').classList.toggle('off', s._off); }
    total();
  });
  $('go').disabled = !TL.shots.length; total();
}
function used() { return TL.shots.filter(s => !s._off); }
function total() { const t = used().reduce((a, s) => a + s.duration_s, 0); $('total').textContent = `${used().length} shots · ${t.toFixed(1)} s`; }
$('go').onclick = async () => {
  let lastTrack = ''; $('jobtrack').textContent = '';
  $('go').disabled = true; $('progBox').hidden = false; $('prog').style.width = '0'; $('jobmsg').textContent = 'starting…';
  try {
    const body = {title: TL.title, slug: $('slug').value.trim(), preset: $('preset').value, crossfade_s: +$('xf').value,
      shots: used().map(({id, image, duration_s, motion, overlay}) => ({id, image, duration_s, motion, overlay}))};
    const {job_id} = await api('/api/assemble', body);
    for (;;) {
      const j = await api('/api/job/' + job_id);
      $('prog').style.width = Math.round(j.progress * 100) + '%'; $('jobmsg').textContent = j.status === 'running' ? Math.round(j.progress * 100) + '%' : '';
      lastTrack = j.track || '';
      if (j.status === 'error') throw new Error(j.error);
      if (j.status === 'done') break;
      await sleep(1500);
    }
    $('jobmsg').textContent = 'done';
    $('jobtrack').textContent = lastTrack ? 'Track: ' + lastTrack : '';
    $('player').innerHTML = `<video controls src="/api/output/${encodeURIComponent(body.slug)}/final.mp4?v=${Date.now()}"></video>
      <div><a href="/api/output/${encodeURIComponent(body.slug)}/final.mp4?download=1">Download ${esc(body.slug)}.mp4</a></div>`;
    outputs();
  } catch (e) { $('jobmsg').innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  $('go').disabled = false;
};
async function outputs() {
  const o = await api('/api/outputs');
  $('outputs').innerHTML = o.map(x => `<div><a href="${esc(x.url)}" target="_blank">${esc(x.slug)}.mp4</a> <span class="muted">${(x.bytes / 1048576).toFixed(1)} MB · ${new Date(x.mtime * 1000).toLocaleString()}</span></div>`).join('') || '<span class="muted">None yet.</span>';
}
async function about() {
  const [cfg, backlog] = await Promise.all([api('/api/cutforge/config'), api('/api/backlog')]);
  $('tagline').textContent = cfg.tagline; $('role').textContent = cfg.role; $('consumes').textContent = cfg.consumes; $('consumed_by').textContent = cfg.consumed_by;
  $('routes').innerHTML = (cfg.routes || []).map(r => `<tr><td><code>${esc(r.method)} ${esc(r.path)}</code></td><td>${esc(r.desc)}</td></tr>`).join('');
  $('deps').innerHTML = (cfg.deps || []).map(d => `<li>${esc(d)}</li>`).join(''); $('risks').innerHTML = (cfg.risks || []).map(d => `<li>${esc(d)}</li>`).join('');
  $('backlog').innerHTML = backlog.map(s => `<h3>${esc(s.section)}</h3><ul>${s.items.map(i => `<li class="${i.done ? 'done' : ''}">${i.done ? '&#9745;' : '&#9744;'} ${esc(i.text)}</li>`).join('')}</ul>`).join('');
}
init();
