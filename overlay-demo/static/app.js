const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name=token]').content;
let muted = false, pending = null, busy = false, rec = null, wantTalk = false;

async function api(path, body, type = 'application/json') {
  const res = await fetch(path, {method: 'POST', headers: {'X-Token': token, 'Content-Type': type}, body});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

function add(text, cls = 'msg') {
  const el = document.createElement('div');
  el.className = cls; el.textContent = text;   // never innerHTML: tool output is untrusted
  $('log').append(el); $('log').scrollTop = $('log').scrollHeight;
}

const hush = () => window.speechSynthesis?.cancel();

function speak(text) {
  hush();
  if (muted || !window.speechSynthesis) return;
  // only voices installed on the device, so reply text is not sent to a cloud voice
  const local = speechSynthesis.getVoices().filter(v => v.localService && v.lang.startsWith('en'));
  if (!local.length) return;
  const u = new SpeechSynthesisUtterance(text);
  u.voice = local.find(v => v.lang === 'en-IN') || local.find(v => v.default) || local[0];
  speechSynthesis.speak(u);
}

function show(reply) {
  for (const s of reply.steps) add(`${s.decision.toUpperCase().padEnd(5)} ${s.tool}  ${s.target}`, 'tool');
  add(reply.result);
  pending = reply.approval || null;
  $('card').hidden = !pending;
  if (pending) {
    $('cardTitle').textContent = `Approve ${pending.tool} on ${pending.target}?`;
    $('cardDetail').textContent = pending.detail;
    $('text').blur();
  }
  speak(reply.speech);
}

async function run(path, payload) {
  if (busy) return;
  busy = true; hush(); $('status').textContent = 'Working…';
  try { show(await api(path, JSON.stringify(payload))); $('status').textContent = 'Ready'; }
  catch (e) { $('status').textContent = e.message; }
  busy = false;
}

function send() {
  const text = $('text').value.trim();
  if (!text || busy) return;
  add(text, 'msg me'); $('text').value = ''; $('card').hidden = true; pending = null;
  run('/api/ask', {text});
}

function decide(approve) {
  if (!pending || busy) return;
  const id = pending.id; pending = null; $('card').hidden = true;
  run('/api/approve', {id, approve});
}

async function toWav(blob) {                     // whisper.cpp wants 16 kHz mono PCM
  const ctx = new AudioContext();
  const audio = await ctx.decodeAudioData(await blob.arrayBuffer());
  await ctx.close();
  const off = new OfflineAudioContext(1, Math.ceil(audio.duration * 16000), 16000);
  const src = off.createBufferSource(); src.buffer = audio; src.connect(off.destination); src.start();
  const pcm = (await off.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const str = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  str(0, 'RIFF'); view.setUint32(4, 36 + pcm.length * 2, true); str(8, 'WAVEfmt ');
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true); view.setUint32(28, 32000, true); view.setUint16(32, 2, true);
  view.setUint16(34, 16, true); str(36, 'data'); view.setUint32(40, pcm.length * 2, true);
  pcm.forEach((x, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  return view.buffer;
}

async function startTalk() {
  if (wantTalk) return;
  wantTalk = true; hush();                        // barge-in: talking always cuts off speech
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const release = () => stream.getTracks().forEach(t => t.stop());
    if (!wantTalk || rec) return release();       // released while the permission prompt was open
    const chunks = [], r = new MediaRecorder(stream);
    r.ondataavailable = e => chunks.push(e.data);
    r.onstop = async () => {
      release();
      $('status').textContent = 'Transcribing on this Mac…';
      try {
        const {text} = await api('/api/transcribe', await toWav(new Blob(chunks, {type: r.mimeType})), 'audio/wav');
        $('text').value = text; $('text').focus(); $('status').textContent = 'Check the text, then press Enter';
      } catch (e) { $('status').textContent = e.message; }
    };
    rec = r; r.start(); $('talk').classList.add('live'); $('status').textContent = 'Listening…';
  } catch { wantTalk = false; $('status').textContent = 'Microphone not available. Type instead.'; }
}

function stopTalk() {
  wantTalk = false; $('talk').classList.remove('live');
  if (rec) { rec.stop(); rec = null; }
}

$('talk').addEventListener('pointerdown', startTalk);
for (const ev of ['pointerup', 'pointerleave', 'pointercancel']) $('talk').addEventListener(ev, stopTalk);
window.addEventListener('blur', stopTalk);       // never leave the mic open
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { hush(); decide(false); }
  else if (e.key === 'Enter' && e.metaKey && pending) { e.preventDefault(); decide(true); }
  else if (e.key === 'Enter' && !e.shiftKey && e.target === $('text')) { e.preventDefault(); send(); }
  else if (e.code === 'Space' && e.target !== $('text')) { e.preventDefault(); if (!e.repeat) startTalk(); }
});
document.addEventListener('keyup', e => { if (e.code === 'Space' && wantTalk) stopTalk(); });
$('send').onclick = send;
$('approve').onclick = () => decide(true);
$('reject').onclick = () => decide(false);
$('mute').onclick = () => {
  muted = !muted; hush();
  $('mute').textContent = muted ? 'Voice off' : 'Voice on';
  $('mute').setAttribute('aria-pressed', muted);
};
window.speechSynthesis?.getVoices();             // warm the voice list
