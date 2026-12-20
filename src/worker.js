#!/usr/bin/env node
// Worker render PaaS v1 — tanpa dependensi npm.
// Mode:
//   node src/worker.js serve                 -> server antrean HTTP (Altare/InstaBox)
//   node src/worker.js render <zip|folder> <folder-hasil>
//
// Kontrak paket job (format cuy, satu ZIP per slot):
//   job.json, naskah.txt, scenes.json,
//   assets/scene-*.webp, assets/pose-*.png, assets/voiceover.mp3,
//   assets/voiceover-word-timings.json,
//   v4: index.html (komposisi HyperFrames)
//   diorama: index.html + src/data.js + render.mjs (siap jalan)
// Kontrak render.mjs diorama: menulis output/raw.mp4 (540x960, boleh tanpa audio)
//   atau output/final.mp4. Worker yang upscale + mux voiceover.
// Kontrak HyperFrames: perintah di env HYPERFRAMES_CMD, placeholder {dir} {out},
//   harus menulis file di {out}. Contoh:
//   HYPERFRAMES_CMD="hyperframes render {dir} --resolution portrait -o {out}"
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';

const ROOT = process.env.WORKER_HOME || path.resolve('data');
const JOBS = path.join(ROOT, 'jobs');
const MAX_ZIP = Number(process.env.MAX_ZIP_MB || 300) * 1024 * 1024;

const log = (...a) => console.log(new Date().toISOString(), ...a);
const ensure = d => fs.mkdirSync(d, { recursive: true });

function run(cmd, args, opts = {}) {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { cwd: opts.cwd, env: { ...process.env, ...(opts.env || {}) } });
    let out = '';
    p.stdout.on('data', d => { out += d; if (opts.echo) process.stdout.write(d); });
    p.stderr.on('data', d => { out += d; if (opts.echo) process.stderr.write(d); });
    p.on('error', reject);
    p.on('close', code => code === 0 ? resolve(out) : reject(new Error(`${cmd} exit ${code}\n${out.slice(-4000)}`)));
  });
}
const sh = (line, opts) => run('/bin/sh', ['-c', line], opts);

// Cek ffmpeg sekali saat serve mulai; hasil dipakai log + /health.
function cekFfmpeg() {
  try {
    const r = spawnSync('ffmpeg', ['-version'], { encoding: 'utf8', timeout: 10000 });
    const first = String(r.stdout || r.stderr || '').split('\n')[0].trim();
    if (r.status === 0 && first) return { ada: true, versi: first };
  } catch {}
  return { ada: false, versi: null };
}

async function ffprobe(file) {
  const out = await run('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file]);
  return JSON.parse(out);
}

function validateJob(dir) {
  const jobPath = path.join(dir, 'job.json');
  if (!fs.existsSync(jobPath)) throw new Error('job.json tidak ada di paket');
  const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
  for (const k of ['slot', 'gaya']) if (!job[k]) throw new Error(`job.json: field "${k}" wajib ada`);
  if (!['v4', 'diorama', 'dummy'].includes(job.gaya)) throw new Error(`gaya tidak dikenal: ${job.gaya} (v4|diorama|dummy)`);
  const warnings = [];
  for (const f of ['naskah.txt', 'scenes.json']) if (!fs.existsSync(path.join(dir, f))) warnings.push(`${f} tidak ada`);
  if (!fs.existsSync(path.join(dir, 'assets/voiceover.mp3'))) warnings.push('assets/voiceover.mp3 tidak ada (hasil akan senyap)');
  if (job.gaya === 'v4' && !fs.existsSync(path.join(dir, 'index.html'))) throw new Error('gaya v4 butuh index.html komposisi HyperFrames');
  if (job.gaya === 'diorama' && !fs.existsSync(path.join(dir, 'render.mjs'))) throw new Error('gaya diorama butuh render.mjs siap jalan');
  return { job, warnings };
}

async function extractZip(zip, dest) {
  ensure(dest);
  const listing = await run('unzip', ['-Z1', zip]);
  for (const name of listing.split('\n').filter(Boolean)) {
    if (name.startsWith('/') || name.split('/').includes('..')) throw new Error(`isi ZIP tidak aman: ${name}`);
  }
  await run('unzip', ['-o', '-q', zip, '-d', dest]);
  // Kalau ZIP membungkus satu folder, masuk ke folder itu.
  const entries = fs.readdirSync(dest);
  if (entries.length === 1 && fs.statSync(path.join(dest, entries[0])).isDirectory()
      && !fs.existsSync(path.join(dest, 'job.json'))) return path.join(dest, entries[0]);
  return dest;
}

async function renderDummy(job, outDir) {
  const dur = Math.min(Number(job.target_durasi_detik || 3), 10);
  const raw = path.join(outDir, 'raw.mp4');
  await run('ffmpeg', ['-y', '-f', 'lavfi', '-i',
    `color=c=0x14532d:s=1080x1920:r=30:d=${dur}`, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', raw]);
  return raw;
}

async function renderV4(dir, outDir) {
  const tpl = process.env.HYPERFRAMES_CMD;
  if (!tpl) throw new Error('HYPERFRAMES_CMD belum diset di worker (perintah render HyperFrames). Paket v4 diterima, tapi mesin render belum terpasang.');
  const raw = path.join(outDir, 'raw.mp4');
  const cmd = tpl.replaceAll('{dir}', JSON.stringify(dir)).replaceAll('{out}', JSON.stringify(raw));
  await sh(cmd, { cwd: dir, echo: true });
  if (!fs.existsSync(raw)) throw new Error('HyperFrames selesai tapi tidak menulis file output');
  return raw;
}

// Cari Chrome sistem; bila tidak ada tapi paket memakai puppeteer-core,
// pasang paket puppeteer (mengunduh chrome-headless-shell) di folder paket
// lalu kembalikan path executable-nya untuk env CHROME_PATH render.mjs.
async function ensureChrome(dir) {
  const candidates = [process.env.CHROME_PATH, process.env.PUPPETEER_EXECUTABLE_PATH,
    process.env.HYPERFRAMES_BROWSER_PATH, '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable'];
  const found = candidates.find(p => p && fs.existsSync(p));
  if (found) return found;
  if (!fs.existsSync(path.join(dir, 'node_modules/puppeteer-core'))) return null;
  let version = '';
  try {
    const pkg = JSON.parse(fs.readFileSync(path.join(dir, 'package.json'), 'utf8'));
    version = (pkg.dependencies && pkg.dependencies['puppeteer-core']) || '';
  } catch {}
  const cacheDir = path.join(dir, '.puppeteer-cache');
  const env = { PUPPETEER_CACHE_DIR: cacheDir };
  log(`Chrome sistem tidak ditemukan; install puppeteer${version ? '@' + version : ''} (chrome-headless-shell) di folder paket`);
  await run('npm', ['install', '--no-save', '--no-audit', '--no-fund', 'puppeteer' + (version ? '@' + version : '')],
    { cwd: dir, echo: true, env });
  const exe = (await run('node', ['--input-type=module', '-e',
    "import p from 'puppeteer'; console.log(p.executablePath())"], { cwd: dir, env })).trim().split('\n').pop();
  if (!exe || !fs.existsSync(exe)) throw new Error('puppeteer terpasang tapi executable Chrome tidak ditemukan: ' + exe);
  log('Chrome dari puppeteer: ' + exe);
  return exe;
}

async function renderDiorama(dir, outDir) {
  ensure(path.join(dir, 'output'));
  // Dependensi paket (mis. puppeteer-core) belum tentu terpasang di mesin.
  if (fs.existsSync(path.join(dir, 'package.json')) && !fs.existsSync(path.join(dir, 'node_modules/puppeteer-core')))
    await run('npm', ['install', '--omit=dev', '--no-audit', '--no-fund'], { cwd: dir, echo: true });
  const chrome = await ensureChrome(dir);
  const env = { OUTPUT_DIR: path.join(dir, 'output') };
  if (chrome) { env.CHROME_PATH = chrome; env.PUPPETEER_EXECUTABLE_PATH = chrome; }
  await run('node', ['render.mjs'], { cwd: dir, echo: true, env });
  for (const cand of ['output/raw.mp4', 'output/final.mp4', 'raw.mp4', 'final.mp4']) {
    const p = path.join(dir, cand);
    if (fs.existsSync(p)) return p;
  }
  throw new Error('render.mjs selesai tapi output/raw.mp4 tidak ditemukan');
}

// Samakan ke 1080x1920 + mux voiceover bila video belum punya audio.
async function finalize(raw, dir, outDir) {
  const info = await ffprobe(raw);
  const v = info.streams.find(s => s.codec_type === 'video');
  if (!v) throw new Error('file render tidak punya stream video');
  const hasAudio = info.streams.some(s => s.codec_type === 'audio');
  const vo = path.join(dir, 'assets/voiceover.mp3');
  const final = path.join(outDir, 'final.mp4');
  const args = ['-y', '-i', raw];
  const needScale = v.width !== 1080 || v.height !== 1920;
  if (!hasAudio && fs.existsSync(vo)) args.push('-i', vo);
  if (needScale) args.push('-vf', 'scale=1080:1920:flags=lanczos,unsharp=5:5:0.6:5:5:0.0');
  args.push('-c:v', needScale ? 'libx264' : 'copy');
  if (needScale) args.push('-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p');
  if (hasAudio) args.push('-c:a', 'copy');
  else if (fs.existsSync(vo)) args.push('-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '160k');
  args.push('-movflags', '+faststart', final);
  await run('ffmpeg', args);
  return final;
}

async function makeExtras(final, outDir) {
  const preview = path.join(outDir, 'preview-ringan.mp4');
  await run('ffmpeg', ['-y', '-i', final, '-vf', 'scale=540:960', '-c:v', 'libx264', '-crf', '28',
    '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '96k', preview]);
  const thumb = path.join(outDir, 'thumbnail.jpg');
  await run('ffmpeg', ['-y', '-ss', '1', '-i', final, '-frames:v', '1', '-q:v', '3', thumb]);
  return { preview, thumb };
}

export async function renderJob(input, outDir) {
  const started = Date.now();
  ensure(outDir);
  const lines = [];
  const say = m => { lines.push(`[${new Date().toISOString()}] ${m}`); log(m); };
  let dir = input;
  if (fs.statSync(input).isFile()) {
    if (fs.statSync(input).size > MAX_ZIP) throw new Error('ZIP melebihi batas ukuran');
    say(`ekstrak ZIP ${path.basename(input)}`);
    dir = await extractZip(input, path.join(outDir, 'paket'));
  }
  const { job, warnings } = validateJob(dir);
  warnings.forEach(w => say('PERINGATAN: ' + w));
  say(`job slot=${job.slot} gaya=${job.gaya} judul=${job.judul || job.hook || '-'}`);
  const raw = job.gaya === 'dummy' ? await renderDummy(job, outDir)
    : job.gaya === 'v4' ? await renderV4(dir, outDir)
    : await renderDiorama(dir, outDir);
  say(`render mentah selesai: ${raw}`);
  const final = await finalize(raw, dir, outDir);
  const { preview, thumb } = await makeExtras(final, outDir);
  const info = await ffprobe(final);
  const v = info.streams.find(s => s.codec_type === 'video');
  const status = {
    ok: true, slot: job.slot, gaya: job.gaya,
    durasi_detik: Number(info.format.duration), lebar: v.width, tinggi: v.height,
    ada_audio: info.streams.some(s => s.codec_type === 'audio'),
    file: { final: 'final.mp4', preview: 'preview-ringan.mp4', thumbnail: 'thumbnail.jpg', log: 'log-render.txt' },
    ukuran_byte: { final: fs.statSync(final).size, preview: fs.statSync(preview).size, thumbnail: fs.statSync(thumb).size },
    lama_render_detik: Math.round((Date.now() - started) / 1000),
    warnings, selesai: new Date().toISOString(),
  };
  fs.writeFileSync(path.join(outDir, 'status.json'), JSON.stringify(status, null, 2));
  say(`SELESAI slot=${job.slot} ${v.width}x${v.height} ${status.durasi_detik}s dalam ${status.lama_render_detik}s`);
  fs.writeFileSync(path.join(outDir, 'log-render.txt'), lines.join('\n') + '\n');
  return status;
}

// ---- Server antrean (satu render jalan, sisanya antre) ----
function serve() {
  ensure(JOBS);
  const ffmpeg = cekFfmpeg();
  log(ffmpeg.ada ? ffmpeg.versi : 'ffmpeg TIDAK ADA');
  const queue = [];
  let busy = false;
  // Token: env WORKER_TOKEN, atau file token.txt di folder script ini
  // (jalur Altare Software tidak punya env custom, jadi token di-upload sebagai file).
  let token = process.env.WORKER_TOKEN || '';
  if (!token) {
    const scriptDir = path.dirname(new URL(import.meta.url).pathname);
    for (const p of [path.join(scriptDir, 'token.txt'), path.resolve('token.txt')]) {
      try { token = fs.readFileSync(p, 'utf8').trim(); if (token) break; } catch {}
    }
  }
  log(token ? 'auth token AKTIF (header x-worker-token wajib)' : 'PERINGATAN: tanpa token, endpoint terbuka');
  const jobFile = id => path.join(JOBS, id, 'status.json');
  const writeStatus = (id, s) => { ensure(path.join(JOBS, id)); fs.writeFileSync(jobFile(id), JSON.stringify(s, null, 2)); };

  async function pump() {
    if (busy || !queue.length) return;
    busy = true;
    const id = queue.shift();
    const dir = path.join(JOBS, id);
    try {
      writeStatus(id, { ok: null, state: 'rendering', mulai: new Date().toISOString() });
      const status = await renderJob(path.join(dir, 'paket.zip'), path.join(dir, 'hasil'));
      writeStatus(id, { ...status, state: 'done' });
    } catch (e) {
      writeStatus(id, { ok: false, state: 'failed', error: String(e.message || e), selesai: new Date().toISOString() });
      log('GAGAL', id, e.message);
    }
    busy = false;
    pump();
  }

  const server = http.createServer((req, res) => {
    const send = (code, obj) => { res.writeHead(code, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)); };
    if (token && req.headers['x-worker-token'] !== token) return send(401, { error: 'token salah' });
    const url = new URL(req.url, 'http://x');
    if (req.method === 'GET' && url.pathname === '/health')
      return send(200, { ok: true, antre: queue.length, sibuk: busy, ffmpeg: ffmpeg.ada, ffmpeg_versi: ffmpeg.versi });
    if (req.method === 'POST' && url.pathname === '/jobs') {
      const id = crypto.randomUUID().slice(0, 8);
      ensure(path.join(JOBS, id));
      const ws = fs.createWriteStream(path.join(JOBS, id, 'paket.zip'));
      let size = 0;
      req.on('data', c => { size += c.length; if (size > MAX_ZIP) req.destroy(); });
      req.pipe(ws);
      ws.on('finish', () => {
        writeStatus(id, { ok: null, state: 'queued', diterima: new Date().toISOString() });
        queue.push(id); pump();
        send(202, { id, state: 'queued' });
      });
      return;
    }
    const m = url.pathname.match(/^\/jobs\/([\w-]+)(\/hasil\/([\w.-]+))?$/);
    if (req.method === 'GET' && m) {
      const id = m[1];
      if (!fs.existsSync(jobFile(id))) return send(404, { error: 'job tidak ditemukan' });
      if (m[3]) {
        const file = path.join(JOBS, id, 'hasil', path.basename(m[3]));
        if (!fs.existsSync(file)) return send(404, { error: 'file hasil belum ada' });
        res.writeHead(200, { 'content-type': 'application/octet-stream' });
        return fs.createReadStream(file).pipe(res);
      }
      return send(200, JSON.parse(fs.readFileSync(jobFile(id), 'utf8')));
    }
    send(404, { error: 'rute tidak dikenal: GET /health, POST /jobs (body=ZIP), GET /jobs/:id, GET /jobs/:id/hasil/<file>' });
  });
  const port = Number(process.env.PORT || 8080);
  server.listen(port, '0.0.0.0', () => log(`worker dengar di 0.0.0.0:${port}, data di ${ROOT}`));
}

const [mode, a, b] = process.argv.slice(2);
if (mode === 'serve') serve();
else if (mode === 'render' && a && b) {
  renderJob(path.resolve(a), path.resolve(b))
    .then(s => console.log(JSON.stringify(s, null, 2)))
    .catch(e => { console.error('GAGAL:', e.message); process.exit(1); });
} else {
  console.log('Pakai: node src/worker.js serve | render <zip|folder> <folder-hasil>');
}
