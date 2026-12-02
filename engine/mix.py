import json, subprocess, sys
voice, bed, base_db, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
drop = float(sys.argv[5]) if len(sys.argv) > 5 else 22.98
tp = sys.argv[6] if len(sys.argv) > 6 else '-1.8'
# music: base gain, small lift at the opening and at the drop (22.98 s), sidechain-ducked by the voice
mus_gain = (f"volume='{base_db}dB',"
            "volume='if(lt(t,0.9),1.6,1)':eval=frame,"
            f"volume='if(between(t,{drop-0.08:.2f},{drop+0.5:.2f}),1.8,1)':eval=frame")
graph = (f"[0:a]highpass=f=80,afftdn=nr=6:nf=-50,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=120:makeup=2,"
         f"equalizer=f=3200:t=q:w=1.2:g=2,asplit=2[v][sc];"
         f"[1:a]{mus_gain}[m0];"
         f"[m0][sc]sidechaincompress=threshold=0.025:ratio=7:attack=15:release=380:makeup=1[m];"
         f"[v][m]amix=inputs=2:normalize=0:duration=first,volume=4dB,alimiter=limit=0.70:attack=2:release=60:level=disabled[mx]")
def run(extra_af, dst, measure=False):
    cmd = ['ffmpeg', '-y', '-i', voice, '-i', bed, '-filter_complex', graph + (';[mx]' + extra_af + '[o]' if extra_af else ''), '-map', '[o]' if extra_af else '[mx]']
    cmd += (['-f', 'null', '-'] if measure else ['-ar', '48000', '-c:a', 'pcm_s24le', dst])
    return subprocess.run(cmd, capture_output=True, text=True)
r = run('loudnorm=I=-14:TP='+tp+':LRA=11:print_format=json', None, True)
j = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])
ln = (f"loudnorm=I=-14:TP={tp}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
      f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,"
      # loudnorm's linear mode does not hold the ceiling on every ffmpeg (the cloud's peaked at +0.3): a 4x oversampled limiter does
      f"aresample=192000,alimiter=limit={10 ** (float(tp) / 20):.4f}:attack=1:release=50:level=disabled,aresample=48000")
r = run(ln, out)
print('mixed', out, j['input_i'], j['input_tp'], r.returncode)
