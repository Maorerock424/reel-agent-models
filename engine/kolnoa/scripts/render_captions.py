"""KOLNOA's approved deterministic Hebrew word-pop caption renderer.

Input is verified, audio-aligned words, NOT unverified ASR timestamps.
The renderer never transcribes, changes audio, or sends files externally.
"""
from pathlib import Path
import argparse,json,math,subprocess,shutil
from PIL import ImageFont

SKILL=Path(__file__).resolve().parents[1]
HEADER='''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Rubik Black,112,&H00FFFFFF,&H0000E8FF,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''

def frame(t,fps):return math.ceil((t-1e-8)*fps)/fps

def stamp(t):
    # Floor centiseconds AFTER frame rounding; ceiling would delay an extra frame.
    n=math.floor(max(0,t)*100+1e-7)
    return f'{n//360000}:{n//6000%60:02d}:{n//100%60:02d}.{n%100:02d}'

def geometry(words,style):
    parts=[]
    for word in words:
        text=word['text']
        if any(ch in text for ch in ('{','}','\\','\n')):raise ValueError('Unsupported ASS control character')
        size=round(word.get('size',112)*1.2)
        if word.get('asset')=='kolnoa_wordmark':
            face=ImageFont.truetype(style['font_path'],size)
            ink_height=-face.getbbox('של',anchor='ls')[1]*1000/1532
            parts.append(dict(text=text,start=word['start'],size=size,gold=False,
                              width=ink_height*style['inline_logo_ratio'],descent=size*466/1532,
                              asset='kolnoa_wordmark',ink_height=ink_height))
            continue
        strings=[text[:-1],'?'] if text.endswith('?') else [text]
        for s in strings:
            face=ImageFont.truetype(style['font_path'],size)
            # libass Windows metrics differ from Pillow hhea metrics.
            width=face.getlength(s)*1000/1532
            parts.append(dict(text=s,start=word['start'],size=size,gold=word.get('gold',False),width=width,descent=size*466/1532))
    gaps=[2 if parts[i+1]['text']=='?' else 18 for i in range(len(parts)-1)]
    total=sum(w['width'] for w in parts)+sum(gaps)
    if total>=880:raise ValueError(f'Phrase too wide: {total:.1f}px. Split at a spoken word boundary.')
    right=540+total/2
    scale=style['scale']
    for i,w in enumerate(parts):
        # Scale original, approved pixel geometry uniformly about its baseline.
        old_x=round(right-w['width']/2)
        w.update(x=540+(old_x-540)*scale,y=1240+w['descent']*scale,
                 size=w['size']*scale,
                 on=frame(w['start'],style['fps'])+style['delay_frames']/style['fps'])
        right-=w['width']+(gaps[i] if i<len(gaps) else 0)
    return parts

def write_ass(timeline,style,path):
    events=[];audit=[];previous=-1
    for group in timeline['groups']:
        end=frame(group['end'],style['fps'])+style['delay_frames']/style['fps']
        if not group['words']:raise ValueError('Empty phrase')
        for word in group['words']:
            if word['start']<previous:raise ValueError('Non-monotonic spoken onsets')
            previous=word['start']
        for w in geometry(group['words'],style):
            if end<=w['on']:raise ValueError('Word starts after phrase ends')
            row={k:w[k] for k in ('text','on','size','x','y')}|{'stop':end}
            if w.get('asset'):
                row.update(asset=w['asset'],width=w['width']*style['scale'],height=w['ink_height']*style['scale'],baseline=1240)
                audit.append(row)
                continue
            audit.append(row)
            color='&H0000E8FF&' if w['gold'] else '&H00FFFFFF&'
            base=(f"\\an2\\pos({w['x']:.3f},{w['y']:.3f})\\fnRubik Black\\fs{w['size']:.3f}\\shad0"
                  '\\fscx86\\fscy86\\t(0,85,\\fscx106\\fscy106)\\t(85,200,\\fscx100\\fscy100)\\fad(20,50)')
            s=style['scale']
            layers=[(0,base+f'\\bord0\\blur{10*s:.3f}\\1c&H00000000&\\1a&H90&'),
                    (1,base+f'\\bord{5*s:.3f}\\blur{15*s:.3f}\\1c{color}\\3c{color}\\1a&HDD&\\3a&HDD&'),
                    (2,base+f'\\bord{1.5*s:.3f}\\blur{5*s:.3f}\\1c{color}\\3c{color}\\1a&HB0&\\3a&HB0&'),
                    (3,base+f'\\bord0\\blur0\\1c{color}\\1a&H00&')]
            for layer,style_text in layers:
                events.append(f"Dialogue: {layer},{stamp(w['on'])},{stamp(end)},Main,,0,0,0,,{{{style_text}}}{w['text']}")
    path.write_text(HEADER+'\n'.join(events)+'\n',encoding='utf-8-sig')
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--timeline',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--ffmpeg')
    p.add_argument('--font',type=Path)
    p.add_argument('--fps',type=float)
    p.add_argument('--scale',type=float)
    p.add_argument('--delay-frames',type=int)
    p.add_argument('--logo',type=Path)
    p.add_argument('--inline-logo',type=Path)
    p.add_argument('--ass-only',action='store_true')
    a=p.parse_args()
    if not a.input.is_file():p.error('Input file does not exist')
    if a.input.resolve()==a.output.resolve():p.error('Output must differ from source')
    style=json.loads((SKILL/'assets/style.json').read_text(encoding='utf-8'))
    timeline=json.loads(a.timeline.read_text(encoding='utf-8-sig'))
    style['fps']=a.fps or timeline.get('fps',style['fps'])
    for k in ('scale','delay_frames'):
        if getattr(a,k) is not None:style[k]=getattr(a,k)
    font = a.font or SKILL/style['font_path']
    style['font_path']=str(font.resolve())
    if not font.is_file():p.error('Font file missing')
    if a.inline_logo:
        from PIL import Image
        style['inline_logo_asset']=str(a.inline_logo.resolve())
        with Image.open(a.inline_logo) as image:style['inline_logo_ratio']=image.width/image.height
    if any(w.get('asset') for g in timeline['groups'] for w in g['words']) and not a.inline_logo:
        p.error('Inline logo tokens require --inline-logo')
    if style['scale']<=0 or style['fps']<=0 or style['delay_frames']<0:p.error('Invalid scale, fps or delay')
    out=a.output.resolve();out.parent.mkdir(parents=True,exist_ok=True)
    scratch=out.parent/(out.stem+'_render');scratch.mkdir(exist_ok=True)
    ass=scratch/'captions.ass'
    audit=write_ass(timeline,style,ass)
    (scratch/'caption-audit.json').write_text(json.dumps(dict(style=style,words=audit),ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Caption layout ready: {len(timeline["groups"])} phrases; {len(audit)} display tokens',flush=True)
    if a.ass_only:return
    ffmpeg=a.ffmpeg or shutil.which('ffmpeg')
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:p.error('Install imageio-ffmpeg or provide --ffmpeg')
    (scratch/'fonts').mkdir(exist_ok=True)
    shutil.copy2(font,scratch/'fonts'/font.name)
    command=[ffmpeg,'-hide_banner','-loglevel','error','-y','-i',str(a.input.resolve())]
    base='[0:v]scale=1080:1920:flags=lanczos,setsar=1,ass=captions.ass:fontsdir=fonts[captioned]'
    if a.logo:
        shutil.copy2(a.logo,scratch/'logo.png')
        command+=['-i','logo.png']
        # A soft alpha shadow maintains legibility over bright snow, without a panel.
        crop=f'crop=iw:{style["logo_crop_height"]}:0:0,' if style.get('logo_crop_height') else ''
        logo_x=str(style['logo_x']-20) if 'logo_x' in style else '(W-w)/2'
        filt=base+(';[1:v]'+crop+'scale='+str(style['logo_width'])+':-1:flags=lanczos,format=rgba,pad=iw+40:ih+40:20:20:color=black@0,split=2[mark][shadow0]'
                    ';[shadow0]colorchannelmixer=rr=0:gg=0:bb=0:aa=0.65,gblur=sigma=5[shadow]'
                    ';[shadow][mark]overlay=0:0:format=auto[logo]'
                    f';[captioned][logo]overlay={logo_x}:{style["logo_y"]-20}:format=auto,format=yuv420p[v]')
        if style.get('logo_ai'):
            shutil.copy2(SKILL/'assets/brand_ai.ass',scratch/'brand_ai.ass')
            filt=filt.replace('format=yuv420p[v]','ass=brand_ai.ass,format=yuv420p[v]')
    else:filt=base+';[captioned]format=yuv420p[v]'
    inline=[row for row in audit if row.get('asset')=='kolnoa_wordmark']
    for k,row in enumerate(inline):
        inline_name=f'inline_{k}.png'
        shutil.copy2(SKILL/'assets'/style['inline_logo_asset'],scratch/inline_name)
        input_index=1+bool(a.logo)+k
        command+=['-loop','1','-framerate',str(style['fps']),'-i',inline_name]
        previous=f'pre_inline_{k}'
        filt=filt.removesuffix('[v]')+f'[{previous}]'
        on,stop=row['on'],row['stop']
        animation=(f'if(lt(t,{on}),1,if(lt(t,{on+.085}),.86+.20*(t-{on})/.085,'
                   f'if(lt(t,{on+.2}),1.06-.06*(t-{on+.085})/.115,1)))')
        filt+=(f";[{input_index}:v]scale=w='floor({row['width']}*{animation}+.5)':h='floor({row['height']}*{animation}+.5)':eval=frame:flags=lanczos,"
               f"format=rgba,fade=t=in:st={on:.6f}:d=0.02:alpha=1,fade=t=out:st={stop-.05:.6f}:d=0.05:alpha=1,"
               f'pad=iw+40:ih+40:20:20:color=black@0:eval=frame,split=2[inline_mark{k}][inline_shadow0{k}]'
               f';[inline_shadow0{k}]colorchannelmixer=rr=0:gg=0:bb=0:aa=.55,gblur=sigma=7[inline_shadow{k}]'
               f';[inline_shadow{k}][inline_mark{k}]overlay=0:0:format=auto[inline_logo{k}]'
               f";[{previous}][inline_logo{k}]overlay=x='{row['x']}-w/2':y='1240-h+20':enable='gte(t,{on:.6f})*lt(t,{stop:.6f})':shortest=1:format=auto,format=yuv420p[v]")
    command+=['-filter_complex',filt,'-map','[v]','-map','0:a:0','-map_metadata','-1','-map_chapters','-1',
              '-c:v','libx264','-preset','medium','-crf','17','-profile:v','high','-level:v','4.2',
              '-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
              '-c:a','copy','-movflags','+faststart','-progress','pipe:1','-nostats',str(out)]
    (scratch/'render-command.json').write_text(json.dumps(command,ensure_ascii=False,indent=2),encoding='utf-8')
    subprocess.run(command,cwd=scratch,check=True)
    print(f'EXPORTED {out}',flush=True)

if __name__=='__main__':main()
