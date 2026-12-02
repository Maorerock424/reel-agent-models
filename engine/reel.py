"""Reel engine for the student's own take: one talking video in, a finished vertical reel out.
(c) Maor Edri. For personal use by his live students only. Not to be redistributed, resold or built into a product. See LICENSE.txt.
usage (from this folder):
  python3 reel.py scan FOLDER         -> suggests which file is the talk / b-roll / narration / song
  python3 reel.py prep VIDEO          -> remotion/public/plate.mp4 + voice.wav, work/meta.json
  python3 reel.py words               -> work/words.json: Hebrew, heard twice; the agent marks key words and never retypes text
  python3 reel.py media FILE...       -> remotion/public/u/mN.(mp4|jpg), work/music.wav
  python3 reel.py build               -> work/props.json from work/plan.json + work/words.json
  python3 reel.py render OUT.mp4      -> render, captions, music mix, loudness
  python3 reel.py check OUT.mp4       -> work/sheet.jpg + flash / loudness / tail checks
"""
import json, sys, os, re, subprocess, shutil
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
WK, RM = ROOT / 'work', ROOT / 'remotion'
PUB = RM / 'public'
FPS, CW, CH = 25, 1080, 1920
CARD_LEFT, CARD_BOTTOM, HEAD_BOTTOM = 716, 898, 448  # side card and title zone in Reel.tsx
LOW_TITLE = 820                                      # top of the second title zone: on the chest, just above the captions
FONT = ROOT / 'kolnoa' / 'assets' / 'fonts' / 'Rubik-900.ttf'
HEAR_DIR = os.environ.get('REEL_HEAR', '/home/claude/dl/wmodel/he-turbo')   # put there by setup.sh
ALIGN_DIR = os.environ.get('REEL_ALIGN', '/home/claude/dl/align-he')   # model.onnx + vocab.json: wav2vec2 Hebrew CTC (imvladikon/wav2vec2-xls-r-300m-lm-hebrew, Apache-2.0)
HEAR_HF = 'ivrit-ai/whisper-large-v3-turbo-ct2'       # the same model, straight from HuggingFace where it is reachable
LOOK = os.environ.get('REEL_LOOK', 'clean')   # 'clean': the student's own colour, untouched (default). 'gold': Maor's studio grade - his talking-head look only, never on a student's footage by default.


def sh(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)

def out(cmd):
    return subprocess.run([str(c) for c in cmd], capture_output=True, check=True).stdout

BIDI = re.compile('[‎‏‪-‮⁦-⁩]')
def load(name): return json.loads((WK / name).read_text(encoding='utf-8'))
def save(name, data): (WK / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')

def audio16k(path):
    # first_pts=0: sample 0 is timestamp 0, so times found here are the file's own timestamps
    return np.frombuffer(out(['ffmpeg', '-v', 'error', '-i', path, '-vn', '-af', 'aresample=16000:async=1:first_pts=0', '-ac', '1', '-f', 's16le', '-']), np.int16).astype(np.float32) / 32768

def speech(a):
    """10 ms energy envelope and the speech mask (same rule as Maor's caption re-timing)."""
    n = len(a) // 160
    env = 20 * np.log10(np.sqrt((a[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-6)
    return env, env > np.percentile(env, 95) - 24

def duration(path):
    return float(out(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]).decode().strip())


# ---------------------------------------------------------------- prep
LUT = np.interp(np.arange(256) / 255.0, [0, 0.25, 0.5, 0.75, 1.0], [0.025, 0.205, 0.49, 0.78, 0.955]).astype(np.float32)
def grade(u8):
    """Maor's contrast curve + teal shadows / warm highlights; BGR uint8 in, float 0..1 out"""
    g = LUT[u8]
    lum = g.mean(axis=2, keepdims=True)
    g += (1 - lum) ** 2 * np.array([0.03, 0.006, -0.02], np.float32) + lum ** 2 * np.array([-0.025, 0.008, 0.03], np.float32)
    g -= lum; g *= 0.93; g += lum
    return g

def graded_copy(src, dst, vf, crf):
    """re-encode a clip through the grade (plus a soft vignette), strip by strip on every core"""
    from concurrent.futures import ThreadPoolExecutor
    cores = os.cpu_count() or 2; pool = ThreadPoolExecutor(cores)
    yy, xx = np.mgrid[0:CH, 0:CW].astype(np.float32)
    light = ((1 - 0.38 * np.clip(((xx - CW / 2) / 700) ** 2 + ((yy - 900) / 1150) ** 2, 0, 1)) * (0.75 + 0.25 * np.clip((yy - 60) / 260, 0, 1)))[..., None].astype(np.float32) * 255
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(src), '-an', '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{CW}x{CH}', '-r', str(FPS), '-i', '-',
                            '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf), '-pix_fmt', 'yuv420p', str(dst)], stdin=subprocess.PIPE)
    while True:
        buf = dec.stdout.read(CW * CH * 3)
        if len(buf) < CW * CH * 3: break
        g = np.concatenate(list(pool.map(grade, np.array_split(np.frombuffer(buf, np.uint8).reshape(CH, CW, 3), cores)))); g *= light
        enc.stdin.write(np.clip(g, 0, 255, out=g).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait(); dec.wait()

def layout(W, H, face, dark=False):
    """Where the speaker sits in the 1080x1920 frame. face = (cx, top, w, h) in source pixels, or None."""
    cw = min(W, H * 9 / 16); ch = min(H, cw * 16 / 9)
    fcx, ftop, fw, fh, reach, rise = (tuple(face) + (0, 0))[:6] if face else (W / 2, H * 0.3, W * 0.22 * (cw / W), H * 0.15, 0, 0)
    cx0 = float(np.clip(fcx - cw / 2, 0, W - cw)); cy0 = float(np.clip(ftop + fh / 2 - ch * 0.4, 0, H - ch))
    k = CW / cw                                             # source px -> frame px at full size
    S = float(np.clip(300 / (fw * k), 0.84, 1.0)) if dark else 1.0   # only a dark-edged shot shrinks: its border is invisible
    FW, FH = int(round(CW * S / 2)) * 2, int(round(CH * S / 2)) * 2
    px, pw, ptop, ph = (fcx - cx0) * k * S, fw * k * S, (ftop - cy0) * k * S, fh * k * S
    FX = (CW - FW) // 2
    right = FX + px + pw / 2 + reach * k * S
    if right > CARD_LEFT - 30: FX = max(0, int(FX - (right - (CARD_LEFT - 30))))
    FY = CH - FH
    hair = FY + ptop - 0.45 * ph - rise * k * S
    if dark: FY += int(np.clip(HEAD_BOTTOM + 10 - hair, 0, 170))   # push down (crops waist) so titles clear the hair
    hair = FY + ptop - 0.45 * ph - rise * k * S; chin = FY + ptop + 1.15 * ph
    zone = 'top' if hair >= HEAD_BOTTOM - 8 else 'low' if chin <= LOW_TITLE - 40 else None   # titles: above the head, else on the chest, else none
    f = {'cx': FX + px, 'cy': FY + ptop + ph / 2, 'w': pw, 'top': FY + ptop, 'hair': FY + ptop - 0.45 * ph - rise * k * S, 'right': FX + px + pw / 2 + reach * k * S}
    return {'crop': [int(cw) // 2 * 2, int(ch) // 2 * 2, int(cx0), int(cy0)], 'S': S, 'FW': FW, 'FH': FH, 'FX': FX, 'FY': FY,
            'face': {a: round(b) for a, b in f.items()}, 'face_found': face is not None, 'horizontal': W > H,
            'card_clear': bool(f['right'] <= CARD_LEFT - 10 or f['top'] >= CARD_BOTTOM + 10), 'title_zone': zone, 'dark_edges': bool(dark)}

def find_face(video, t0, dur):
    import cv2
    det = cv2.CascadeClassifier(str(ROOT / 'face.xml'))   # bundled: OpenCV 5 wheels ship without the cascades
    assert not det.empty(), 'FACE DETECTOR MISSING: engine/face.xml'
    boxes, size, edge = [], None, []
    for i in range(12):
        png = out(['ffmpeg', '-v', 'error', '-ss', f'{t0 + dur * (i + 0.5) / 12:.2f}', '-i', video, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'])
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if img is None: continue
        size = (img.shape[1], img.shape[0])
        sc = 640 / max(size)
        g = cv2.cvtColor(cv2.resize(img, None, fx=sc, fy=sc), cv2.COLOR_BGR2GRAY)
        hh, ww = g.shape; edge.append(max(g[:, :ww // 16].mean(), g[:, -ww // 16:].mean(), g[:hh // 12].mean()))
        fs = det.detectMultiScale(g, 1.1, 6, minSize=(40, 40))
        if len(fs):
            x, y, w, h = max(fs, key=lambda b: b[2] * b[3]) / sc
            boxes.append((x + w / 2, y, w, h))
    dark = bool(edge) and float(np.median(edge)) < 60
    if len(boxes) < 3: return size, None, dark
    b = np.array(boxes); cx, top, w, h = np.median(b, 0)
    reach = float(np.percentile(b[:, 0] + b[:, 2] / 2, 90) - (cx + w / 2)); rise = float(top - np.percentile(b[:, 1], 10))   # how far the face moves right / up
    return size, (cx, top, w, h, max(0.0, reach), max(0.0, rise)), dark

def prep(*videos):
    if LOOK != 'gold': return takes(videos)   # a student's own footage: nothing is decoded or graded here
    assert len(videos) == 1, "Maor's look takes one video"
    import cv2
    video, clean = videos[0], False
    WK.mkdir(exist_ok=True); PUB.mkdir(exist_ok=True)
    a = audio16k(video); env, sp = speech(a); n = len(sp)
    on = [i for i in range(n - 3) if sp[i:i + 3].all()]
    assert on, 'no speech found in the video'
    t0 = max(0.0, on[0] / 100 - 0.2); t1 = min(len(a) / 16000, on[-1] / 100 + 0.03 + 0.7)   # 0.7 s tail after the last word
    (W, H), face, dark = find_face(video, t0, t1 - t0)
    L = layout(W, H, face, dark)
    cw, ch, cx0, cy0 = L['crop']; FW, FH, FX, FY = L['FW'], L['FH'], L['FX'], L['FY']
    vis = min(FH, CH - FY)                                   # rows of the shot that stay in frame
    full = FW == CW and FX == 0 and FY == 0
    # grade: Maor's contrast curve + teal shadows / warm highlights
    yy, xx = np.mgrid[0:CH // 6, 0:CW // 6].astype(np.float32) * 6
    fc = L['face']
    light = (1 - 0.38 * np.clip(((xx - fc['cx']) / 700) ** 2 + ((yy - 900) / 1150) ** 2, 0, 1)) * (0.75 + 0.25 * np.clip((yy - 60) / 260, 0, 1)) \
        * (1 + 0.16 * np.exp(-(((xx - fc['cx']) / 300) ** 2 + ((yy - fc['cy']) / 380) ** 2)))
    light = cv2.resize(light.astype(np.float32), (CW, CH), interpolation=cv2.INTER_LINEAR)[..., None].astype(np.float32)
    mask = np.ones((vis, FW), np.float32); ramp = np.arange(60) / 60.0
    if FX > 0: mask[:, :60] *= ramp[None, :]
    if FX + FW < CW: mask[:, -60:] *= ramp[None, ::-1]
    if FY > 0: mask[:60, :] *= ramp[:, None]
    mask = mask[..., None]
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', video, '-an',
                            '-vf', f'trim=start={t0:.3f}:end={t1:.3f},setpts=PTS-STARTPTS,crop={cw}:{ch}:{cx0}:{cy0},scale={FW}:{FH}:flags=lanczos,fps={FPS}', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{CW}x{CH}', '-r', str(FPS), '-i', '-',
                            '-c:v', 'libx264', '-preset', 'medium', '-crf', '14', '-pix_fmt', 'yuv420p', str(PUB / 'plate.mp4')], stdin=subprocess.PIPE)
    from concurrent.futures import ThreadPoolExecutor
    cores = os.cpu_count() or 2; pool = ThreadPoolExecutor(cores)
    frames = 0
    while True:
        buf = dec.stdout.read(FW * FH * 3)
        if len(buf) < FW * FH * 3: break
        arr = np.frombuffer(buf, np.uint8).reshape(FH, FW, 3)
        g = arr.astype(np.float32) / 255 if clean else np.concatenate(list(pool.map(grade, np.array_split(arr, cores))))
        if full: canvas = g
        else:   # blurred copy of the shot behind it wherever the shot does not reach the frame edge
            small = cv2.resize(g, (CW // 6, CH // 6), interpolation=cv2.INTER_AREA)
            canvas = cv2.resize(cv2.GaussianBlur(small, (0, 0), 4.5), (CW, CH), interpolation=cv2.INTER_LINEAR) * (0.8 if clean else 0.55)
            canvas[FY:FY + vis, FX:FX + FW] = g[:vis] * mask + canvas[FY:FY + vis, FX:FX + FW] * (1 - mask)
        if not clean: canvas *= light   # the grade's vignette belongs to Maor's look only
        canvas *= 255
        enc.stdin.write(np.clip(canvas, 0, 255, out=canvas).astype(np.uint8).tobytes()); frames += 1
    enc.stdin.close(); enc.wait(); dec.wait()
    assert frames > FPS, 'the video is shorter than a second'
    sh(['ffmpeg', '-v', 'error', '-y', '-i', video, '-vn', '-af', f'aresample=48000:async=1:first_pts=0,atrim=start={t0:.3f}:duration={frames / FPS:.3f},asetpts=PTS-STARTPTS',
        '-ac', '2', '-c:a', 'pcm_s16le', PUB / 'voice.wav'])
    meta = dict(L, src=str(video), t0=round(t0, 3), dur=frames / FPS, frames=frames)
    save('meta.json', meta)
    print(json.dumps({k: meta[k] for k in ('dur', 'face_found', 'horizontal', 'card_clear', 'title_zone', 'dark_edges', 'S', 'face')}))


# ---------------------------------------------------------------- takes (the clean look: the student's own files, cut, never re-drawn)
GAP = 0.6   # a pause longer than this inside the talk is cut out (a jump cut); the cut keeps 0.12 s before the voice and 0.18 s after it

def vinfo(video):
    s = json.loads(out(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate,start_time,color_transfer', '-of', 'json', video]))['streams'][0]
    n, d = s['r_frame_rate'].split('/')
    return int(n) / int(d), float(s.get('start_time') or 0), s.get('color_transfer') in ('arib-std-b67', 'smpte2084')

def snap(t, fps, st): return round(st + round((t - st) * fps) / fps, 5)   # onto a frame of the reel

def takes(videos):
    """The talk, from one or more takes in order: where the voice is, every long pause cut out, the face mapped. Writes the joined voice."""
    WK.mkdir(exist_ok=True); PUB.mkdir(exist_ok=True)
    tks, parts, fps = [], [], None
    for k, video in enumerate(videos):
        video = str(Path(video).resolve()); name = Path(video).name
        assert out(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video]).strip(), f'NO SOUND: {name} has no sound, so it is not the talk'
        vf, st, hdr = vinfo(video); fps = fps or vf
        a = audio16k(video); env, sp = speech(a); end = len(a) / 16000
        on = [i for i in range(len(sp) - 3) if sp[i:i + 3].all()]
        assert on, f'NO SPEECH: no voice found in {name}'
        runs = [[on[0], on[0] + 3]]
        for i in on[1:]:
            if i - runs[-1][1] > GAP * 100: runs.append([i, i + 3])
            else: runs[-1][1] = i + 3
        for j, (r0, r1) in enumerate(runs):
            first, last = k == 0 and j == 0, k == len(videos) - 1 and j == len(runs) - 1
            a0, a1 = snap(max(st, r0 / 100 - (0.2 if first else 0.12)), fps, st), snap(min(end, r1 / 100 + (0.7 if last else 0.18)), fps, st)
            if a1 - a0 >= 2 / fps: parts.append({'take': k, 'a': a0, 'b': a1})
        (W, H), face, _ = find_face(video, runs[0][0] / 100, (runs[-1][1] - runs[0][0]) / 100)
        tks.append(dict(layout(W, H, face), src=video, fps=vf, st=st, hdr=hdr, end_b=parts[-1]['b'],
                        cut_end=runs[-1][1] / 100 + 0.1 >= end))   # cut_end: the file stops on the last word. Full frame always: never shrunk
    retime(dict(takes=tks, parts=parts, src_fps=fps), [])
    m = load('meta.json'); span = sum(max(p['b'] for p in parts if p['take'] == k) - min(p['a'] for p in parts if p['take'] == k) for k in range(len(tks)))
    print(json.dumps({'takes': len(tks), 'jump_cuts': len(parts) - len(tks), 'seconds': round(m['dur'], 2), 'pauses_cut_s': round(span - m['dur'], 1),
                      **{k: m[k] for k in ('src_fps', 'hdr', 'title_zone', 'card_clear', 'horizontal', 'face_found', 'cut_end')}}))

def retime(m, ws):
    """Save the take list, the joined voice and every word moved onto the new timeline (words keep their place in the source)."""
    P, T = m['parts'], m['takes']
    assert P, 'nothing left of the talk'
    m['dur'] = sum(p['b'] - p['a'] for p in P); m['frames'] = round(m['dur'] * FPS)
    m['hdr'] = any(t['hdr'] for t in T); m['face_found'] = all(t['face_found'] for t in T); m['horizontal'] = any(t['horizontal'] for t in T)
    m['card_clear'] = all(t['card_clear'] for t in T)
    m['title_zone'] = T[0]['title_zone'] if len({t['title_zone'] for t in T}) == 1 else None
    m['cut_end'] = T[P[-1]['take']]['cut_end'] and P[-1]['b'] >= T[P[-1]['take']]['end_b'] - 1e-6   # the reel ends where their file stops talking
    save('meta.json', m)
    if ws: save('words.json', ws)
    ins, g, n, i = [], '', 0, 0
    for k, tk in enumerate(T):
        ps = [p for p in P if p['take'] == k]
        if not ps: continue
        ins += ['-i', tk['src']]
        g += f'[{i}:a]aresample=48000,asplit={len(ps)}' + ''.join(f'[x{n + j}]' for j in range(len(ps))) + ';'
        g += ''.join(f"[x{n + j}]atrim=start={p['a']}:end={p['b']},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={p['b'] - p['a'] - 0.012:.5f}:d=0.012[y{n + j}];" for j, p in enumerate(ps))
        n += len(ps); i += 1
    g += ''.join(f'[y{j}]' for j in range(n)) + f'concat=n={n}:v=0:a=1[a]'
    sh(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', g, '-map', '[a]', '-ac', '2', '-c:a', 'pcm_s16le', PUB / 'voice.wav'])

def drop(spans):
    """Cut words out of the talk - a false start, a retake, an 'אה': reel.py drop 35-39 12"""
    m, ws, heard = load('meta.json'), load('words.json'), load('heard.json')
    assert 'parts' in m, 'drop works on the clean look only'
    kill = sorted({i for s in spans for i in range(int(s.split('-')[0]), int(s.split('-')[-1]) + 1)})
    assert kill and kill[-1] < len(ws) and len(kill) < len(ws), f'word numbers go from 0 to {len(ws) - 1}'
    P, fps, D = m['parts'], m['src_fps'], m['dur']
    def where(t):   # reel time -> (take, time in its source file)
        o = 0.0
        for p in P:
            if t < o + (p['b'] - p['a']) or p is P[-1]: return p['take'], p['a'] + t - o
            o += p['b'] - p['a']
    runs = []
    for i in kill:
        if runs and runs[-1][1] == i - 1: runs[-1][1] = i
        else: runs.append([i, i])
    gone = []   # reel-time spans to remove
    for A, B in runs:
        prev, nxt = (ws[A - 1] if A else None), (ws[B + 1] if B + 1 < len(ws) else None)
        x0 = 0.0 if prev is None else ws[A]['start'] - min(0.12, (ws[A]['start'] - prev['end']) / 2)
        x1 = D if nxt is None else ws[B]['end'] + min(0.18, (nxt['start'] - ws[B]['end']) / 2)
        if prev is None: x1 = max(x1, nxt['start'] - 0.2)              # the new first word keeps its lead-in
        if nxt is None: x0 = min(max(x0, prev['end'] + 0.05 + 1 / fps), prev['end'] + 0.7)   # the new last word keeps its tail (check wants 0.05 s; snapping to a frame can take half a frame)
        gone.append((where(x0), where(x1)))
    new = []
    for p in P:
        keep = [(p['a'], p['b'])]
        for (k0, s0), (k1, s1) in gone:
            nxt_keep = []
            for a, b in keep:
                lo = s0 if k0 == p['take'] else (-1e9 if k0 < p['take'] else 1e9)
                hi = s1 if k1 == p['take'] else (-1e9 if k1 < p['take'] else 1e9)
                if a < lo: nxt_keep.append((a, min(b, lo)))
                if b > hi: nxt_keep.append((max(a, hi), b))
            keep = nxt_keep
        st = m['takes'][p['take']]['st']
        new += [{'take': p['take'], 'a': snap(a, fps, st), 'b': snap(b, fps, st)} for a, b in keep if snap(b, fps, st) - snap(a, fps, st) >= 2 / fps]
    def moved(t):
        k, s = where(t); o = 0.0
        for p in new:
            if p['take'] == k and p['a'] - 0.02 <= s <= p['b'] + 0.02: return round(o + min(max(s, p['a']), p['b']) - p['a'], 3)
            o += p['b'] - p['a']
        return None
    out_ws = []
    for i, w in enumerate(ws):
        if i in kill: continue
        s, e = moved(w['start']), moved(w['end'])
        assert s is not None, f'word {i} "{w["text"]}" fell into the cut'
        out_ws.append(dict(w, start=s, end=e if e is not None and e > s else round(s + 0.1, 3)))
    m['parts'] = new
    retime(m, out_ws); save('heard.json', [h for i, h in enumerate(heard) if i not in kill])
    print(' '.join(w['text'] for w in out_ws)); print(json.dumps({'words': len(out_ws), 'seconds': round(load('meta.json')['dur'], 2)}))
    for i, w in enumerate(out_ws): print(i, w['start'], w['text'])


# ---------------------------------------------------------------- words
_M = []
def hearing():
    """The Hebrew-tuned large model, or nothing: a weaker model writes wrong captions (small heard "עם המליצל תיסות" for "היא ממליצה על טיסות")."""
    if not _M:
        from faster_whisper import WhisperModel
        try: _M.append(WhisperModel(HEAR_DIR if os.path.isdir(HEAR_DIR) else HEAR_HF, device='cpu', compute_type='int8', cpu_threads=os.cpu_count() or 2))
        except Exception as e: sys.exit(f'HEARING MODEL MISSING ({e}). Run setup.sh again. Do not go on with another model.')
    return _M[0]

def norm(t): return re.sub(r'[^א-ת0-9a-z]', '', t.lower())

def hear(a, **kw):
    segs, _ = hearing().transcribe(a, language='he', word_timestamps=True, temperature=0, condition_on_previous_text=False, **kw)
    ws = []
    for s in segs:
        for x in s.words:
            t = BIDI.sub('', x.word).strip()
            if not norm(t): continue
            if ws and (t[0] in '-־' or re.match(r'^[,.]\d', t)):   # "מ" + "-400" + ",000" is one written word
                ws[-1] = (ws[-1][0] + t, ws[-1][1], x.end, min(ws[-1][3], x.probability))
            else: ws.append((t, x.start, x.end, x.probability))
    return ws

_A = []
def aligner():
    if not _A:
        try:
            import onnxruntime as ort
            v = json.loads((Path(ALIGN_DIR) / 'vocab.json').read_text(encoding='utf-8'))
            so = ort.SessionOptions(); so.intra_op_num_threads = os.cpu_count() or 2
            _A.append((ort.InferenceSession(str(Path(ALIGN_DIR) / 'model.onnx'), so, providers=['CPUExecutionProvider']), v))
        except Exception as e: sys.exit(f'ALIGNER MISSING ({e}). Run setup.sh again. Do not go on without it.')
    return _A[0]

def emissions(a):
    """per-frame letter log-probabilities and the time of each frame; 20 s windows, 2 s overlap, only the middle of each window is kept"""
    sess, v = aligner()
    x = ((a - a.mean()) / (a.std() + 1e-7)).astype(np.float32) if v['normalize'] else a.astype(np.float32)
    ems, times, step, win, pad = [], [], 18 * 16000, 22 * 16000, 2 * 16000
    for s0 in range(0, max(1, len(x) - pad), step):
        e = sess.run(None, {'audio': x[None, s0:s0 + win]})[0][0]
        t = s0 / 16000 + np.arange(len(e)) * 0.02
        keep = (t >= (s0 + pad) / 16000 if s0 else t >= 0) & (t < (s0 + step + pad) / 16000)
        ems.append(e[keep]); times.append(t[keep])
    return np.concatenate(ems), np.concatenate(times)

def viterbi(em, tokens, blank, star):
    """best path through the CTC trellis; returns the first frame of every token. A '*' token may last many frames (an unknown word)."""
    T, N = len(em), len(tokens)
    assert T >= N, 'more letters than sound frames'
    hold = np.where(tokens == star, np.maximum(em[:, [blank]], em[:, [star]]), em[:, [blank]])   # T x N: cost of staying on a token
    tr = np.full((T + 1, N + 1), -np.inf); tr[0, 0] = 0; tr[1:, 0] = np.cumsum(em[:, blank])
    for t in range(T):
        tr[t + 1, 1:] = np.maximum(tr[t, 1:] + hold[t], tr[t, :-1] + em[t, tokens])
    j, t, first = N, T, [0] * N
    while j > 0 and t > 0:
        if tr[t - 1, j - 1] + em[t - 1, tokens[j - 1]] >= tr[t - 1, j] + hold[t - 1, j - 1]: first[j - 1] = t - 1; j -= 1
        t -= 1
    return first

def ctc_starts(a, texts):
    """when each word starts in the voice. Digits and Latin letters (400, AI) are matched as 'any sound'."""
    sess, v = aligner(); vocab, blank = v['vocab'], v['blank']
    em, ft = emissions(a)
    star = em.shape[1]; em = np.concatenate([em, np.delete(em, blank, 1).max(1, keepdims=True)], 1)
    tokens, owner, sep = [], [], vocab.get('|')
    for k, t in enumerate(texts):
        ids = []
        for run in re.findall(r'[0-9A-Za-z]+|[^0-9A-Za-z]', t):
            if re.match(r'[0-9A-Za-z]', run): ids.append(star)
            elif run in vocab and run != '|': ids.append(vocab[run])
        ids = ids or [star]
        if k and sep is not None: tokens.append(sep); owner.append(-1)
        tokens += ids; owner += [k] * len(ids)
    first = viterbi(em, np.array(tokens), blank, star)
    starts = [None] * len(texts)
    for f, o in zip(first, owner):
        if o >= 0 and starts[o] is None: starts[o] = float(ft[f])
    return starts

def spelled(ws):
    """the same number written two ways reads the same: 400,000 / 400 אלף / 1.5 מיליון"""
    s = ' '.join(ws).replace(',', '')
    for word, mul in (('אלף', 1000), ('מיליון', 10 ** 6)):
        s = re.sub(rf'(\d+(?:\.\d+)?)\s*{word}', lambda m: str(round(float(m.group(1)) * mul)), s)
    return norm(s)

def edits(A, B):
    """what listen B heard differently from listen A: {(i1, i2): [B's words for A[i1:i2]]}"""
    import difflib
    return {(i1, i2): B[j1:j2] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, [norm(x) for x in A], [norm(x) for x in B], autojunk=False).get_opcodes() if tag != 'equal'}

def vote(A, B, C):
    """2 of 3 wins. Returns (words, indexes of words where all three listens differ, how many listens heard each word)."""
    eb, ec = edits(A, B), edits(A, C)
    out, unsure, n3, i = [], set(), [], 0
    both = {k: v for k, v in eb.items() if k in ec}
    cb = {i for k in eb for i in range(*k)}; cc = {i for k in ec for i in range(*k)}
    while i <= len(A):
        ins = both.get((i, i))                       # a word both other listens heard and A missed
        if ins is not None and [norm(x) for x in ins] == [norm(x) for x in ec[(i, i)]]: out += ins; n3 += [2] * len(ins)
        span = next((k for k in both if k[0] == i and k[1] > i), None)
        if span:                                     # both other listens disagree with A here
            if [norm(x) for x in eb[span]] == [norm(x) for x in ec[span]]: out += eb[span]; n3 += [2] * len(eb[span])   # and agree with each other: they win (may be nothing: A imagined a word)
            else: unsure.update(range(len(out), len(out) + span[1] - span[0])); out += A[span[0]:span[1]]; n3 += [1] * (span[1] - span[0])
            i = span[1]; continue
        if i < len(A):
            if i in cb and i in cc: unsure.add(len(out))   # both others differ here, each in its own way
            out.append(A[i]); n3.append(1 + (i not in cb) + (i not in cc))   # otherwise at least one other listen heard the same
        i += 1
    return out, unsure, n3

def selftest_vote():
    assert spelled(['מ-400,000']) == spelled(['מ-400', 'אלף']) and spelled(['1.5', 'מיליון']) == spelled(['1,500,000']) and spelled(['400']) != spelled(['40'])
    A = 'אוקיי אוקיי תעשה יותר עם אנרגיה'.split(); B = 'אוקיי תעשה יותר עם אנרגיה'.split()
    assert vote(A, B, B)[:2] == (B, set())                                   # a word only one listen heard is dropped
    assert vote(B, A, B)[:2] == (B, set()) and vote(B, A, B)[2] == [3, 3, 3, 3, 3] and vote(B, B, B)[2] == [3] * 5                                   # one listen imagining a word changes nothing
    assert vote('אני המצא סיבה'.split(), 'אני אמצא סיבה'.split(), 'אני אמצא סיבה'.split())[0] == 'אני אמצא סיבה'.split()
    w, u, v = vote('אני א סיבה'.split(), 'אני ב סיבה'.split(), 'אני ג סיבה'.split()); assert u == {1} and w[1] == 'א' and v == [3, 1, 3]

def words():
    a = audio16k(PUB / 'voice.wav'); env, sp = speech(a); n = len(sp)
    HA = hear(a, beam_size=5)
    # second listen, cut differently; third listen on the voice as it will sound after the mix. A word they do not all hear is not trusted.
    mixed = np.frombuffer(out(['ffmpeg', '-v', 'error', '-i', PUB / 'voice.wav', '-af', 'highpass=f=80,afftdn=nr=6:nf=-50,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=120:makeup=2,equalizer=f=3200:t=q:w=1.2:g=2,aresample=16000',
                               '-ac', '1', '-f', 's16le', '-']), np.int16).astype(np.float32) / 32768
    HB, HC = hear(a, beam_size=1, vad_filter=True), hear(mixed, beam_size=5)
    A, B2, C2 = ([x[0] for x in L] for L in (HA, HB, HC))
    text, unsure, heard3 = vote(A, B2, C2)
    from collections import Counter
    top = Counter(zip(map(norm, text), map(norm, text[1:]))).most_common(1)
    if top and top[0][1] >= 4 and top[0][1] * 2 >= 0.6 * len(text):   # the hearing model's tell for music or noise: one phrase over and over
        print(f'NOT A TALK: "{" ".join(text[:6])}..." repeats again and again - this is a song or noise, not someone speaking'); sys.exit(1)
    alt = {}
    if text == A:
        for L in (B2, C2):
            for (i1, i2), other in edits(A, L).items():
                if i2 - i1 == 1 and len(other) == 1: alt[i1] = other[0]
    def pin(text):
        starts = ctc_starts(a, [w['text'] for w in text])
        ws, last = [], -1.0
        for k, w in enumerate(text):
            t = max(round(starts[k], 2), round(last + 0.04, 2)); last = t
            ws.append(dict(w, start=t))
        for k, w in enumerate(ws):   # a word ends where the voice stops before the next word
            lo, hi = int(w['start'] * 100) + 5, min(n, int((ws[k + 1]['start'] if k + 1 < len(ws) else n / 100) * 100))
            end, run = hi, 0
            for j in range(lo, hi):                      # last silence of 80 ms or more inside the word's span
                run = run + 1 if not sp[j] else 0
                if run == 8: end = j - 7
            w['end'] = round(max(end, lo) / 100, 2)
        return ws
    text = [dict({'text': word, 'votes': heard3[k]}, **({'alt': alt[k]} if heard3[k] < 3 and k in alt else {}), **({'unsure': True} if k in unsure else {}))
            for k, word in enumerate(text)]
    # Speech the vote has no words for (one listen heard a false start, or none heard it) would be glued onto the nearest word.
    # Each such stretch is heard again on its own, three ways; what that vote keeps goes in as "missed" words for the agent to judge.
    import difflib
    rough, wins, cov = [None] * len(text), [], np.zeros(n + 1, bool)
    for L in (HA, HB, HC):
        for t, s, e, p in L: cov[max(0, int(s * 100) - 10):int(e * 100) + 10] = True
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [norm(w['text']) for w in text], [norm(x[0]) for x in L], autojunk=False).get_opcodes():
            if tag == 'equal':
                for i, j in zip(range(i1, i2), range(j1, j2)): rough[i] = rough[i] if rough[i] is not None else L[j][1]
            elif tag == 'insert' and j2 - j1 >= 2: wins.append((L[j1 - 1][2] if j1 else 0.0, L[j2][1] if j2 < len(L) else n / 100))   # this listen heard 2+ words the vote left out
    for i in range(len(text)): rough[i] = rough[i] if rough[i] is not None else (rough[i - 1] + 0.01 if i else 0.0)
    j = 0
    while j < n:   # speech no listen put a word on
        if sp[j] and not cov[j]:
            lo, hi = j, j
            while lo > 0 and not cov[lo - 1]: lo -= 1
            while hi < n and not cov[hi]: hi += 1
            if sp[j:hi].sum() >= 30: wins.append((lo / 100, hi / 100))
            j = hi
        j += 1
    wins.sort(); merged = []
    for g0, g1 in wins:
        if g1 - g0 < 0.3: continue
        if merged and g0 <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], g1)
        else: merged.append([g0, g1])
    for g0, g1 in reversed(merged):
        s0, s1 = int(g0 * 16000), int(g1 * 16000)
        got = vote(*[[x[0] for x in hear(p[s0:s1], **kw)] for p, kw in ((a, dict(beam_size=5)), (a, dict(beam_size=1)), (mixed, dict(beam_size=5)))])
        if ''.join(map(norm, got[0])) in ('', 'תודה', 'תודהרבה', 'תודהשצפיתם', 'תודהרבהשצפיתם'): continue   # the model's stock invention on noise
        at = sum(r < (g0 + g1) / 2 for r in rough)
        text[at:at] = [{'text': t, 'votes': v, 'missed': True} for t, v in zip(got[0], got[2])]
        rough[at:at] = [g0] * len(got[0])
    ws = pin(text)
    save('words.json', ws); save('heard.json', [w['text'] for w in ws])
    print(' '.join(('??' if w.get('unsure') else '') + w['text'] for w in ws))
    print(json.dumps({'words': len(ws), 'unsure': [f"{i}:{w['text']}" for i, w in enumerate(ws) if w.get('unsure')]}, ensure_ascii=False))
    for i, w in enumerate(ws):
        if w.get('alt'): print(f"HEARD TWO WAYS: word {i} \"{w['text']}\" / \"{w['alt']}\"")
    runs = []
    for i, w in enumerate(ws):
        if w.get('missed'):
            if runs and runs[-1][-1] == i - 1: runs[-1].append(i)
            else: runs.append([i])
    for run in runs:
        print(f"MISSED BY THE FIRST LISTEN: words {run[0]}-{run[-1]} \"{' '.join(ws[i]['text'] for i in run)}\" - a false start, a retake or an aside is dropped (reel.py drop {run[0]}-{run[-1]}); a real sentence stays")
    for i, w in enumerate(ws): print(i, w['start'], w['text'])


# ---------------------------------------------------------------- media
def media(files):
    (PUB / 'u').mkdir(parents=True, exist_ok=True); WK.mkdir(exist_ok=True)
    reg = load('media.json') if (WK / 'media.json').exists() else {}
    for f in files:
        f = Path(f); ext = f.suffix.lower(); assert f.is_file(), f'missing file: {f}'
        if ext in ('.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg'):
            sh(['ffmpeg', '-v', 'error', '-y', '-i', f, '-vn', '-ac', '2', '-ar', '48000', WK / 'music.wav'])
            reg[f.name] = {'kind': 'music', 'dur': round(duration(WK / 'music.wav'), 2)}
        elif ext in ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.bmp'):
            name = f'u/m{len(reg) + 1}.jpg'
            sh(['ffmpeg', '-v', 'error', '-y', '-i', f, '-frames:v', '1', '-vf', "scale='min(1600,iw)':-2", '-q:v', '2', PUB / name])
            reg[f.name] = {'kind': 'image', 'file': name, 'orig': str(f.resolve())}
        else:
            name = f'u/m{len(reg) + 1}.mp4'   # every clip becomes a silent 1080x1920 25 fps cover crop: fits the side card and a full cutaway
            vf = f'scale={CW}:{CH}:force_original_aspect_ratio=increase,crop={CW}:{CH},fps={FPS}'
            if LOOK == 'gold': graded_copy(f, PUB / name, vf, 14)   # Maor's grade, only when he asks for his look
            else: sh(['ffmpeg', '-v', 'error', '-y', '-i', f, '-an', '-vf', vf, '-c:v', 'libx264', '-preset', 'medium', '-crf', '14', '-pix_fmt', 'yuv420p', PUB / name])   # the student's own colour, untouched
            reg[f.name] = {'kind': 'video', 'file': name, 'dur': round(duration(PUB / name), 2), 'orig': str(f.resolve())}   # orig: clean cutaways come straight from it
    save('media.json', reg); print(json.dumps(reg, ensure_ascii=False))


# ---------------------------------------------------------------- scan
def scan(folder):
    """Facts about each file - length, how much of it is loud (speech level), whether a face shows - so the agent decides what it is by watching and listening. Not a verdict: sound energy alone cannot tell a voice from a song, or the talk from a b-roll of the same person."""
    folder = Path(folder)
    VID = {'.mp4', '.mov', '.m4v', '.webm', '.avi', '.mkv'}; AUD = {'.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg'}; IMG = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.bmp'}
    def talking(f):   # fraction of the track that is loud enough to be speech (also high for music)
        try: a = audio16k(f)
        except Exception: return 0.0
        return round(float(speech(a)[1].mean()), 2) if len(a) > 1600 else 0.0
    res = {'videos': [], 'audio': [], 'images': []}
    for f in sorted(folder.iterdir()):
        if not f.is_file(): continue
        e = f.suffix.lower()
        if e in VID:
            try: _, face, _ = find_face(f, 0, min(duration(f), 8))
            except Exception: face = None
            res['videos'].append({'file': f.name, 'seconds': round(duration(f), 1), 'loud': talking(f), 'face': face is not None})
        elif e in AUD: res['audio'].append({'file': f.name, 'seconds': round(duration(f), 1), 'loud': talking(f)})
        elif e in IMG: res['images'].append(f.name)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print('# the talk is the video with a face and speech; audio full of words is narration, audio without is a song. Watch and listen to be sure.')


# ---------------------------------------------------------------- build
_F = {}
def width(ws):
    from PIL import ImageFont
    t = 0
    for w in ws:
        sz = round((136 if w.get('gold') else 112) * 1.2)
        if sz not in _F: _F[sz] = ImageFont.truetype(str(FONT), sz)
        t += _F[sz].getlength(w['text']) * 1000 / 1532
    return t + 18 * (len(ws) - 1)

def phrases(ws, total):
    """1-4 words per phrase, never across a pause or a sentence end, never wider than the frame."""
    gs, cur = [], []
    for w in ws:
        raw = BIDI.sub('', w['text']).strip(); w = dict(w, text=raw.strip('.,;:"״')); w['_end'] = bool(re.search(r'[.?!,:;]$', raw))
        if not w['text']: continue
        if cur:
            p = cur[-1]
            if w.get('br') or p['_end'] or w['start'] - p['end'] > 0.3 or len(cur) >= 4 or width(cur + [w]) > 850 or w['start'] - cur[0]['start'] > 1.8:
                gs.append(cur); cur = []
        cur.append(w)
    if cur: gs.append(cur)
    res = []
    for k, g in enumerate(gs):
        nxt = gs[k + 1][0]['start'] if k + 1 < len(gs) else total
        last = g[-1]['start']
        end = round(max(min(last + 0.75, nxt), min(last + 0.2, nxt)), 3)
        assert end > last, f'phrase ends before its last word: {g}'
        res.append({'end': end, 'words': [{'text': w['text'], 'start': w['start'], 'gold': bool(w.get('gold')), 'size': 136 if w.get('gold') else 112} for w in g]})
    return res

def music_fit(strong_at, dur):
    """Start the song so its biggest lift lands on the student's strong sentence. Returns (start in the song, drop time in the reel)."""
    if strong_at is None: return 0.0, 0.0
    a = np.frombuffer(out(['ffmpeg', '-v', 'error', '-i', WK / 'music.wav', '-ac', '1', '-ar', '8000', '-f', 's16le', '-']), np.int16).astype(np.float32) / 32768
    n = len(a) // 4000
    e = 20 * np.log10(np.sqrt((a[:n * 4000].reshape(n, 4000) ** 2).mean(1)) + 1e-6)   # 0.5 s steps
    best, score = None, 3.0                                                           # a lift under 3 dB is not a drop
    for k in range(8, n - 8):
        start = k * 0.5 - strong_at
        if start < 0 or start + dur > n * 0.5: continue
        s = e[k:k + 8].mean() - e[k - 8:k].mean()
        if s > score: best, score = start, s
    return (round(best, 2) if best is not None else 0.0), strong_at

def build():
    plan, ws, meta = load('plan.json'), load('words.json'), load('meta.json')
    D = meta['dur']; err, note = [], []
    def span(e, what):
        if not (0 <= e['at'] < e['until'] <= D + 0.01): err.append(f'{what}: time {e.get("at")}-{e.get("until")} is outside the video (0-{D:.2f})')
    def asset(name):
        if not (PUB / name).is_file(): err.append(f'missing media file: {name} (run: reel.py media)')
        return name
    med = load('media.json') if (WK / 'media.json').exists() else {}
    lens = {m['file']: m['dur'] for m in med.values() if m.get('kind') == 'video'}
    def fits(name, frm, dur):
        if name in lens and frm + dur > lens[name] + 0.05: err.append(f'{name} is {lens[name]} s long, but {frm}+{dur} s of it is used: it would freeze')
    def overlaps(items, what):
        s = sorted(items, key=lambda e: e['at'])
        for a, b in zip(s, s[1:]):
            if b['at'] < a['until'] - 0.01: err.append(f'{what} overlap: {a["at"]}-{a["until"]} and {b["at"]}-{b["until"]}')
    for a, b in zip(ws, ws[1:]):
        if b['start'] <= a['start']: err.append(f'words out of order at "{b["text"]}" {b["start"]}')
    heard = load('heard.json'); now = [w['text'] for w in ws]
    if now != heard:
        import difflib
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, heard, now, autojunk=False).get_opcodes():
            if tag != 'equal': note.append(f'TEXT CHANGED: heard "{" ".join(heard[i1:i2])}" -> captions "{" ".join(now[j1:j2])}" (allowed only if the user asked for exactly this)')
    look, cap = plan.get('look', 'gold'), plan.get('captions', 'gold')
    if look not in ('gold', 'clean', 'cinema'): err.append(f'look: {look}')
    if cap not in ('glow', 'gold', 'deck'): err.append(f'captions: {cap}')
    cards, heads, events, broll = plan.get('cards', []), plan.get('heads', []), [], []
    for c in cards: span(c, 'card')
    for h in heads: span(h, 'title')
    overlaps(cards, 'cards'); overlaps(heads, 'titles')
    side = meta['card_clear']
    if cards and not side: note.append('the face is close to where the side card sits: inserts are shown as full framed cuts instead')
    for c in cards:
        clips = c['clips']; t = c['at']
        for i, cl in enumerate(clips):
            cl.setdefault('at', round(t, 2)); cl.setdefault('dur', round((c['until'] - cl['at']) / (len(clips) - i), 2)); t = cl['at'] + cl['dur']
            asset(cl['file']); fits(cl['file'], cl.get('from', 0), cl['dur'])
        if side:
            events.append({'t': 'igcard', 'at': c['at'], 'until': c['until'], 'label': c.get('label'),
                           'clips': [dict({'img' if cl['file'].endswith('.jpg') else 'src': cl['file']}, at=cl['at'], dur=cl['dur'], **({'from': cl['from']} if 'from' in cl else {})) for cl in clips]})
        else:
            for cl in clips:
                events.append(dict({'img' if cl['file'].endswith('.jpg') else 'src': cl['file']}, t='full', at=cl['at'], until=round(cl['at'] + cl['dur'], 2), label=c.get('label'), **({'from': cl['from']} if 'from' in cl else {})))
    zone = meta['title_zone']
    if heads and not zone:
        note.append('no free zone for titles in this shot: titles are left out, the key words carry it in the captions'); heads = []
    if heads and zone == 'low': note.append('the head is high in the frame: titles sit on the chest instead of above the head')
    for h in heads:
        beside = side and any(c['at'] < h['until'] and h['at'] < c['until'] for c in cards)
        covered = not side and any(c['at'] < h['until'] and h['at'] < c['until'] for c in cards)
        if covered: err.append(f'title at {h["at"]} sits on a full-frame insert: move it or shorten the insert')
        events.append({'t': 'head', 'at': h['at'], 'until': h['until'], 'lines': h['lines'], 'slam': bool(h.get('slam')), 'x': 360 if beside and zone == 'top' else 540, **({'top': LOW_TITLE} if zone == 'low' else {})})
    for e in plan.get('fx', []):
        if e.get('t') not in ('flash', 'sweep', 'burst', 'cta'): err.append(f'fx: {e.get("t")}')
        if e.get('t') == 'cta': span(e, 'cta'); e.get('logo') and asset(e['logo'])
        if e.get('t') == 'cta' and (not side or any(c['at'] < e['until'] and e['at'] < c['until'] for c in cards)):
            err.append('the offer panel sits where the side card sits: no room for it here')
        events.append(e)
    for b in plan.get('broll', []):
        if not (0 <= b['at'] and b['at'] + b['dur'] <= D + 0.01): err.append(f'b-roll at {b["at"]} is outside the video')
        fits(b['file'], b.get('from', 0), b['dur'])
        broll.append({'src': asset(b['file']), 'at': b['at'], 'dur': b['dur'], 'from': b.get('from', 0)})
    groups = phrases(ws, D)
    mus = plan.get('music') if (WK / 'music.wav').exists() else None
    start, drop = music_fit(mus.get('strong_at'), D) if mus else (0.0, 0.0)
    clean = 'src_fps' in meta   # prep kept the footage untouched: render lays the original file under a transparent graphics layer
    if clean and look == 'gold': err.append('look gold needs Maor\'s grade: run prep and media again with REEL_LOOK=gold')
    if not clean and look == 'clean': err.append('look clean needs untouched footage: run prep and media again without REEL_LOOK=gold')
    cuts = []
    if clean:   # full-frame inserts and b-roll are cut straight from the student's original files in render: own colour, own speed, no zoom
        orig = {m['file']: m['orig'] for m in med.values() if 'orig' in m}
        for e in [e for e in events if e['t'] == 'full']:
            events.remove(e); fn = e.get('src') or e.get('img')
            if fn not in orig: continue   # already reported as a missing media file
            cuts.append({'src': orig[fn], 'img': 'img' in e, 'at': e['at'], 'dur': round(e['until'] - e['at'], 3), 'from': e.get('from', 0)})
        cuts += [{'src': orig[b['src']], 'img': False, 'at': b['at'], 'dur': b['dur'], 'from': b['from']} for b in broll if b['src'] in orig]; broll = []
    if err: print('PLAN ERRORS:\n  ' + '\n  '.join(err)); sys.exit(1)
    props = {'look': look, 'piece': {'plate': '' if clean else 'plate.mp4', 'wav': 'voice.wav', 'frames': meta['frames'], 'events': events}, 'broll': broll,
             'shade': not clean, 'dust': bool(plan.get('dust', not clean))}
    if cap != 'glow':
        props['captions'] = {'style': cap, 'groups': groups}
    else:   # the Glow renderer lays each word out left-to-right, so "ב־AI" is split into its Hebrew prefix and the Latin word
        for g in groups:
            o = []
            for w in g['words']:
                mm = re.match(r'^([\u05d0-\u05ea]+[־-])([A-Za-z0-9].*)$', w['text'])
                o += [dict(w, text=mm.group(1)), dict(w, text=mm.group(2), start=round(w['start'] + 0.04, 3))] if mm else [w]
            g['words'] = o
        save('tl.json', {'fps': FPS, 'groups': groups})
    save('props.json', props)
    save('build.json', {'captions': cap, 'music': bool(mus), 'music_start': start, 'drop_at': drop, 'dur': D, 'clean': clean, 'cuts': cuts})
    print(json.dumps({'phrases': len(groups), 'events': len(events), 'broll': len(broll), 'music': bool(mus), 'music_start': start, 'notes': note}, ensure_ascii=False))
    for g in groups: print(' ', ' '.join(('*' if w['gold'] else '') + w['text'] for w in g['words']))


# ---------------------------------------------------------------- render
def voice_shift(path):
    """seconds by which the voice in `path` is later (+) than the prepared voice"""
    def a8k(p): return np.frombuffer(out(['ffmpeg', '-v', 'error', '-i', p, '-vn', '-af', 'aresample=8000:async=1:first_pts=0', '-ac', '1', '-f', 's16le', '-']), np.int16).astype(np.float32)
    fin, voice = a8k(path), a8k(PUB / 'voice.wav'); n = min(len(fin), len(voice)) - 8000
    return (int(np.argmax(np.correlate(fin[:n + 8000], voice[4000:n + 4000], 'valid'))) - 4000) / 8000

def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    s = r[r.rfind('Summary'):]
    return float(re.search(r'I:\s+(-?[\d.]+)', s).group(1)), float(re.search(r'Peak:\s+(-?[\d.]+)', s).group(1))

TO709 = 'format=gbrp,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'   # any phone / JPEG colour system -> the reel's bt709 limited range, read from the file's own tags
HDR = 'zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p'   # iPhone HDR (HLG / PQ) -> SDR

def colour(path):
    s = json.loads(out(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=pix_fmt,color_space,color_range,color_transfer', '-of', 'json', path]))['streams'][0]
    return [s.get(k, '') for k in ('pix_fmt', 'color_space', 'color_range', 'color_transfer')]

def compose(b, lag, dst, ass_dir):
    """The one and only encode of the student's footage: their original files, cut by time at their own frame rate, the transparent graphics layer on top."""
    m = load('meta.json'); D = b['dur']; fps = m['src_fps']; q = 0.25 / fps
    ins, g, n, i = [], '', 0, 0
    for k, tk in enumerate(m['takes']):
        ps = [p for p in m['parts'] if p['take'] == k]
        if not ps: continue
        fix = HDR if tk['hdr'] else ('' if colour(tk['src'])[1:3] == ['bt709', 'tv'] else TO709)
        cw, ch, cx0, cy0 = tk['crop']; rate = f'fps={fps},' if abs(tk['fps'] - fps) > 0.01 else ''
        ins += ['-i', tk['src']]
        g += (f"[{i}:v]{rate}{fix + ',' if fix else ''}crop={cw}:{ch}:{cx0}:{cy0},scale={CW}:{CH}:flags=lanczos,setsar=1,format=yuv420p,split={len(ps)}"
              + ''.join(f'[s{n + j}]' for j in range(len(ps))) + ';'
              + ''.join(f"[s{n + j}]trim=start={p['a'] - q:.5f}:end={p['b'] - q:.5f},setpts=PTS-STARTPTS[p{n + j}];" for j, p in enumerate(ps)))
        n += len(ps); i += 1
    g += ''.join(f'[p{j}]' for j in range(n)) + f'concat=n={n}:v=1:a=0[v0]'
    L, A = i, i + 1   # the graphics layer and the mixed sound
    ins += ['-i', RM / 'out' / 'layer.mov', '-ss', f'{lag:.4f}', '-i', WK / 'mix.wav']
    for k, c in enumerate(b['cuts']):
        ins += (['-loop', '1', '-framerate', str(m['src_fps']), '-t', f"{c['dur']:.3f}"] if c['img'] else []) + ['-i', c['src']]
        cut = f"trim=start={c['from']}:duration={c['dur']}," if not c['img'] else ''
        g += (f";[{A + 1 + k}:v]{cut}setpts=PTS-STARTPTS+{c['at']}/TB,scale={CW}:{CH}:force_original_aspect_ratio=increase,crop={CW}:{CH},setsar=1,{TO709}[c{k}]"
              f";[v{k}][c{k}]overlay=eof_action=pass:enable='between(t,{c['at']},{c['at'] + c['dur']})'[v{k + 1}]")
    n = len(b['cuts'])
    g += f";[v{n}][{L}:v]overlay=eof_action=pass{',ass=captions.ass:fontsdir=fonts' if ass_dir else ''},format=yuv420p[v]"
    sh(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', g, '-map', '[v]', '-map', f'{A}:a:0', '-t', f'{D:.3f}',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '15', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
        '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', Path(dst).resolve()], cwd=ass_dir or WK)

def render(dst):
    b = load('build.json'); D = b['dur']; (RM / 'out').mkdir(exist_ok=True)
    raw = RM / 'out' / 'reel.mp4'
    cmd = ['npx', 'remotion', 'render', 'src/index.ts', 'Student', 'out/reel.mp4', f'--props={WK / "props.json"}', f'--concurrency={os.cpu_count() or 2}',
           '--offthreadvideo-cache-size-in-bytes=400000000', '--codec=h264', '--crf=12', '--jpeg-quality=100', '--audio-codec=aac', '--audio-bitrate=320k', '--log=error']
    if b.get('clean'):   # graphics only, on a transparent background; the footage never passes through the browser
        cmd[5] = 'out/layer.mov'; cmd = [c for c in cmd if not c.startswith(('--codec', '--crf', '--jpeg', '--audio'))]
        cmd += ['--codec=prores', '--prores-profile=4444', '--pixel-format=yuva444p10le', '--image-format=png', '--color-space=bt709', '--muted']
    if os.path.exists('/usr/bin/google-chrome'): cmd.append('--browser-executable=/usr/bin/google-chrome')
    subprocess.run(subprocess.list2cmdline(cmd) if os.name == 'nt' else cmd, cwd=RM, check=True, shell=os.name == 'nt')
    pic, ass_dir = raw, None
    if b['captions'] == 'glow' and b.get('clean'):   # the Glow words go into the same single encode
        sh([sys.executable, ROOT / 'kolnoa' / 'scripts' / 'render_captions.py', '--input', load('meta.json')['takes'][0]['src'], '--timeline', WK / 'tl.json', '--output', WK / 'cap.mp4', '--fps', FPS, '--ass-only'])
        ass_dir = WK / 'cap_render'; (ass_dir / 'fonts').mkdir(exist_ok=True); shutil.copy2(FONT, ass_dir / 'fonts' / FONT.name)
    elif b['captions'] == 'glow':
        pic = WK / 'cap.mp4'
        sh([sys.executable, ROOT / 'kolnoa' / 'scripts' / 'render_captions.py', '--input', raw, '--timeline', WK / 'tl.json', '--output', pic, '--fps', FPS])
    bed = WK / 'bed.wav'
    if b['music']:
        sh(['ffmpeg', '-v', 'error', '-y', '-stream_loop', '-1', '-ss', b['music_start'], '-i', WK / 'music.wav', '-t', f'{D:.3f}',
            '-af', f'afade=t=in:d=0.04,afade=t=out:st={max(0, D - 1.4):.2f}:d=1.4', '-ar', '48000', '-ac', '2', bed])
    else:
        sh(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-t', f'{D:.3f}', bed])
    for tp in (-3.0, -4.0, -5.0, -6.5):   # the ceiling is proven on the AAC the reel will carry: AAC overshoots, by 2.4 dB on the cloud's ffmpeg (2.12)
        sh([sys.executable, ROOT / 'mix.py', PUB / 'voice.wav', bed, '-14', WK / 'mix.wav', b['drop_at'], str(tp)], stdout=subprocess.DEVNULL)
        sh(['ffmpeg', '-v', 'error', '-y', '-i', WK / 'mix.wav', '-c:a', 'aac', '-b:a', '256k', WK / 'mix_test.m4a'])
        if loudness(WK / 'mix_test.m4a')[1] <= -1.8: break
    lag = voice_shift(WK / 'mix.wav'); lag = lag if 0 < lag < 0.1 else 0.0
    if b.get('clean'): compose(b, lag, dst, ass_dir)
    else: sh(['ffmpeg', '-v', 'error', '-y', '-i', pic, '-ss', f'{lag:.4f}', '-i', WK / 'mix.wav', '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', '-t', f'{D:.3f}', dst])
    for cap in (-4.0, -5.0, -6.0):   # the finished reel is the proof: the cloud's ffmpeg peaked at +0.3 where the test encode passed (2.12). Only the peaks are shaved, the picture is copied
        if loudness(dst)[1] <= -1.8: break
        tmp = Path(dst).with_name('_sound_' + Path(dst).name)
        sh(['ffmpeg', '-v', 'error', '-y', '-i', dst, '-ss', f'{lag:.4f}', '-i', WK / 'mix.wav', '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
            '-af', f'aresample=192000,alimiter=limit={10 ** (cap / 20):.4f}:attack=1:release=50:level=disabled,aresample=48000', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', '-t', f'{D:.3f}', tmp])
        os.replace(tmp, dst)
    print(json.dumps({'out': str(dst), 'seconds': D, 'lufs_peak': loudness(dst)}))


# ---------------------------------------------------------------- check
def check(path):
    D = duration(path); ws = load('words.json')
    sh(['ffmpeg', '-v', 'error', '-y', '-i', path, '-vf', f'fps=30/{D:.3f},scale=216:384,tile=10x3', '-frames:v', '1', '-q:v', '3', WK / 'sheet.jpg'])
    raw = out(['ffmpeg', '-v', 'error', '-i', path, '-vf', 'scale=54:96', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'])
    y = np.frombuffer(raw, np.uint8).reshape(-1, 54 * 96).mean(1)
    d0, d1 = y[1:-1] - y[:-2], y[1:-1] - y[2:]
    flash = [round((i + 1) / FPS, 2) for i in np.where((np.abs(d0) > 12) & (np.abs(d1) > 12) & (np.sign(d0) == np.sign(d1)))[0]]
    lufs, peak = loudness(path)
    caps = [(w['text'], w['start']) for g in phrases(ws, D) for w in g['words']]
    sure = {norm(w['text']) for w in ws if w.get('votes') == 3 or w.get('chosen')}
    fa = audio16k(path); H = hear(fa, beam_size=5); shift = voice_shift(path)
    # timing is measured on the voice as it lies in the reel (voice.wav at the measured shift): music under it pulls the aligner off "AI" and numbers by up to 0.3 s
    again = ctc_starts(audio16k(PUB / 'voice.wav'), [c[0] for c in caps])
    # a number or Latin word is 'any sound' to the aligner and its start is not exact ('1,200' = אלף מאתיים, the gap went between them, 0.3 s late):
    # such a caption passes anywhere after the word before it and up to its aligned start; late is still caught
    loose = lambda i, t: (t if caps[i][1] - shift > t else min(t, max(caps[i][1] - shift, again[i - 1] + 0.1 if i else 0.0))) if re.match(r'\W*[0-9A-Za-z]', caps[i][0]) else t
    off = [round(c[1] - loose(i, t) - shift, 2) for i, (c, t) in enumerate(zip(caps, again))]
    import difflib
    sm = difflib.SequenceMatcher(None, [norm(c[0]) for c in caps], [norm(h[0]) for h in H], autojunk=False)
    hit, late, diff, close = 0, 0.0, [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            hit += i2 - i1
        elif i2 - i1 == j2 - j1 and all(difflib.SequenceMatcher(None, norm(caps[i1 + d][0]), norm(H[j1 + d][0])).ratio() >= 0.7 for d in range(i2 - i1)):
            hit += i2 - i1; close.append(f'{caps[i1][0]} ~ {H[j1][0]}')
        elif i2 - i1 == 1 and j2 - j1 == 1 and norm(caps[i1][0]) in sure:
            hit += 1; close.append(f'{caps[i1][0]} (3 listens) / {H[j1][0]} (the re-listen)')
        elif spelled([c[0] for c in caps[i1:i2]]) == spelled([h[0] for h in H[j1:j2]]):   # "מ-400,000" said as "מ-400 אלף"
            hit += i2 - i1; close.append(f'{" ".join(c[0] for c in caps[i1:i2])} = {" ".join(h[0] for h in H[j1:j2])}')
        else: diff.append(f'captions "{" ".join(c[0] for c in caps[i1:i2])}" / heard "{" ".join(h[0] for h in H[j1:j2])}"')
    frames = int(out(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', path]).decode().strip().strip(','))
    m, b = load('meta.json'), load('build.json')
    want = round(b['dur'] * m['src_fps']) if b.get('clean') else m['frames']
    res = {'sheet': str(WK / 'sheet.jpg'), 'single_frame_flashes_at': flash, 'lufs': lufs, 'peak': peak, 'tail_after_last_word': round(D - ws[-1]['end'], 2),
           'voice_shift_s': round(shift, 3), 'captions_heard_again': f'{hit}/{len(caps)}', 'caption_differences': diff, 'sounds_alike': close, 'caption_early_worst_s': min(off), 'caption_late_worst_s': max(off), 'frames': [frames, want],
           'ok': not diff and min(off) >= -0.06 and max(off) <= 0.06 and abs(shift) <= 0.012 and abs(frames - want) <= 1 and not flash and -15.5 <= lufs <= -13 and peak <= -1.5 and (D - ws[-1]['end'] >= 0.05 or bool(m.get('cut_end')))}   # cut_end: their own file stops on the last word
    if b.get('clean'):   # the footage must be the student's own: standard colour tags, and every checked frame equal to its source frame
        res['colour_tags'] = colour(path); res['own_colour_diff'] = same_as_source(path, b, m)
        res['ok'] = res['ok'] and res['colour_tags'] == ['yuv420p', 'bt709', 'tv', 'bt709'] and (res['own_colour_diff'] is None or res['own_colour_diff'] <= 2.0)
    print(json.dumps(res))

def same_as_source(path, b, m):
    """mean abs difference (0-255) between reel frames and the source frames they came from, at moments with nothing drawn over the shot; caption band left out"""
    busy = [(c['at'], c['at'] + c['dur']) for c in b['cuts']] + [(e['at'], e.get('until', e['at'] + 0.6)) for e in load('props.json')['piece']['events']]
    fps = m['src_fps']; spans, k0 = [], 0
    for p in m['parts']:
        nf = round((p['b'] - p['a']) * fps); spans.append((k0, k0 + nf, p)); k0 += nf
    def grab(f, t, vf):
        # read out at 16 bits: the 8-bit RGB readout rounds 8-bit and 10-bit video differently (a 2/255 false gap on a 10-bit camera file)
        raw = out(['ffmpeg', '-v', 'error', '-ss', f'{max(0, t):.4f}', '-i', f, '-frames:v', '1', '-vf', vf + 'scale=270:480:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb48le', '-'])
        return np.frombuffer(raw, np.uint16).reshape(480, 270, 3).astype(np.float32) / 257
    keep = np.ones(480, bool); keep[255:345] = False   # the caption band
    d = []
    for t in np.linspace(0.5, b['dur'] - 0.5, 16):
        k = int(t * fps)
        if any(a - 0.2 <= t <= z + 0.2 for a, z in busy): continue
        s0, s1, p = next(x for x in spans if x[0] <= k < x[1] or x is spans[-1])
        tk = m['takes'][p['take']]
        if tk['hdr'] or abs(tk['fps'] - fps) > 0.01 or not s0 + 1 <= k < s1 - 1: continue   # tone-mapped or re-timed takes, and frames next to a cut, are not compared
        cw, ch, cx0, cy0 = tk['crop']
        d.append(np.abs(grab(path, (k + 0.5) / fps, '') - grab(tk['src'], p['a'] - tk['st'] + (k - s0 + 0.5) / fps, f'crop={cw}:{ch}:{cx0}:{cy0},'))[keep].mean())
        if len(d) == 8: break
    return round(float(np.mean(d)), 2) if d else None

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ''), sys.argv[2:]
    if cmd == 'selftest':
        # a centred medium face keeps the frame as is; a close-up shrinks and moves left of the card; a horizontal shot is cropped to 9:16
        # roomy shot: full frame, titles above the head, side card fits
        a = layout(1080, 1920, (540, 700, 260, 260)); assert a['S'] == 1.0 and a['FX'] == 0 and a['FY'] == 0 and a['card_clear'] and a['title_zone'] == 'top', a
        # bright close-up: stays full frame (no blurred border), titles go to the chest, inserts become full cuts
        b = layout(1080, 1920, (560, 260, 420, 420)); assert b['S'] == 1.0 and b['FY'] == 0 and not b['card_clear'] and b['title_zone'] == 'low', b
        # the same close-up in a dark studio: shrinks and moves so the card and the titles fit, like Maor's own plate
        d = layout(1080, 1920, (560, 260, 420, 420), dark=True); assert d['S'] < 1 and d['card_clear'], d
        # face fills the frame: no titles at all
        e = layout(1080, 1920, (540, 500, 700, 700)); assert e['title_zone'] is None, e
        c = layout(1920, 1080, (960, 300, 200, 200)); assert c['crop'][0] == 606 and c['horizontal'], c
        ws = [{'text': 'שלום', 'start': 0.1, 'end': 0.4}, {'text': 'לכולם.', 'start': 0.45, 'end': 0.8}, {'text': 'היום', 'start': 1.6, 'end': 1.9, 'gold': True}]
        g = phrases(ws, 3.0); assert [len(x['words']) for x in g] == [2, 1] and g[0]['words'][1]['text'] == 'לכולם' and g[1]['words'][0]['size'] == 136, g
        selftest_vote()
        import cv2; assert not cv2.CascadeClassifier(str(ROOT / 'face.xml')).empty(), 'FACE DETECTOR MISSING: engine/face.xml'
        print('selftest ok')
    elif cmd == 'scan': scan(args[0])
    elif cmd == 'prep': prep(*args)
    elif cmd == 'drop': drop(args)
    elif cmd == 'words': words()
    elif cmd == 'media': media(args)
    elif cmd == 'build': build()
    elif cmd == 'render': render(args[0])
    elif cmd == 'check': check(args[0])
    else: print(__doc__)
