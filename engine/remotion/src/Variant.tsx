import React from 'react';
import {AbsoluteFill, Audio, OffthreadVideo, Sequence, Img, staticFile, useCurrentFrame, interpolate, random, spring, Easing} from 'remotion';
import {
  LookCtx, Look, f, clamp, GOLD, GOLD_GRAD, HE, NUM, IGF, useFonts, pop, CARD, Dust, Sweep, Flash, Card, Clip, KenBurns,
  IGOverlay, Head, GoldText, Small, CountUp, LeftBox, PlayGlyph, Burst, useLook, InVariant, ReelAudio, Speaker, DustOn,
} from './Reel';
import {Captions, CaptionsProps} from './Captions';

export type Line = {k: 'small' | 'gold' | 'num' | 'count'; text?: string; size: number; color?: string; to?: number; suffix?: string; at?: number};
export type Ev =
  | {t: 'full'; at: number; until: number; src?: string; from?: number; img?: string; pos?: string; ig?: {avatar: string; handle: string; verified?: boolean; stats?: [string, string, string, string]}; label?: string}
  | {t: 'head'; at: number; until: number; lines: Line[]; slam?: boolean; x?: number; top?: number}
  | {t: 'chat'; at: number; until: number; from: string; text: string}
  | {t: 'cta'; at: number; until: number; kicker: string; title: string; rows: {big: string; small: string; at: number}[]; button: string; buttonAt: number; logo?: string}
  | {t: 'igcard'; at: number; until: number; clips: {src?: string; img?: string; at: number; dur: number; from?: number}[]; ig?: {avatar: string; handle: string; verified?: boolean; stats?: [string, string, string, string]}; label?: string; jolt?: number}
  | {t: 'photo'; at: number; until: number; img: string; reveal: number; caption: string; chip: string}
  | {t: 'flash'; at: number}
  | {t: 'sweep'; at: number}
  | {t: 'burst'; at: number; x: number; y: number};

export type Piece = {plate: string; wav: string; frames: number; events: Ev[]};
export type BRoll = {src: string; at: number; dur: number; from?: number};


// ---------- pieces ----------
const LineView: React.FC<{l: Line}> = ({l}) => {
  if (l.k === 'small') return <Small size={l.size} color={l.color ?? GOLD}>{l.text}</Small>;
  if (l.k === 'gold') return <GoldText size={l.size}>{l.text}</GoldText>;
  if (l.k === 'num') return <GoldText size={l.size} font={NUM}>{l.text}</GoldText>;
  return <CountUp at={l.at ?? 0} to={l.to ?? 0} suffix={l.suffix ?? ''} size={l.size} />;
};

const FullInsert: React.FC<{e: Extract<Ev, {t: 'full'}>}> = ({e}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  const inF = f(e.at), endF = f(e.until);
  if (frame < inF || frame >= endF) return null;
  const p = (frame - inF) / Math.max(1, endF - inF);
  const cin = look === 'cinema';
  const op = cin ? interpolate(frame, [inF, inF + 6, endF - 6, endF], [0, 1, 1, 0], clamp) : 1;
  const push = cin ? 1 + 0.06 * p : look === 'gold' ? 1.0 + 0.04 * p : 1 + 0.025 * p;
  const SC = (1080 / CARD.w) * push;
  return (
    <AbsoluteFill style={{opacity: op, overflow: 'hidden', background: '#000'}}>
      <div style={{position: 'absolute', left: (1080 - CARD.w * SC) / 2, top: (1920 - CARD.h * SC) / 2, width: CARD.w, height: CARD.h, transform: `scale(${SC})`, transformOrigin: '0 0', overflow: 'hidden'}}>
        {e.src ? <Clip src={e.src} at={e.at} from={e.from ?? 0} dur={e.until - e.at} /> : null}
        {e.img ? <KenBurns src={e.img} at={e.at} dur={e.until - e.at} pos={e.pos ?? '50% 50%'} /> : null}
        {e.ig ? <IGOverlay {...e.ig} /> : null}
      </div>
      {look === 'gold' ? <AbsoluteFill style={{boxShadow: `inset 0 0 0 10px ${GOLD}, inset 0 0 80px rgba(233,196,106,0.45)`}} /> : null}
      {e.label ? (
        <div dir="rtl" style={{position: 'absolute', top: 236, right: 44, transform: `scale(${pop(frame, e.at + 0.2, 12)})`, transformOrigin: '100% 50%', background: look === 'gold' ? undefined : 'rgba(0,0,0,0.6)', backgroundImage: look === 'gold' ? GOLD_GRAD : undefined, border: look === 'gold' ? '3px solid #fff' : '2px solid rgba(255,255,255,0.7)', borderRadius: 999, padding: '10px 30px 13px', color: look === 'gold' ? '#111' : '#fff', fontFamily: HE, fontWeight: look === 'cinema' ? 400 : 900, letterSpacing: look === 'cinema' ? 4 : 0, fontSize: 46, boxShadow: '0 12px 30px rgba(0,0,0,0.5)'}}>{e.label}</div>
      ) : null}
    </AbsoluteFill>
  );
};

// DM / chat message popping in (brand messages you)
const Chat: React.FC<{e: Extract<Ev, {t: 'chat'}>}> = ({e}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  if (frame < f(e.at) || frame >= f(e.until)) return null;
  const p = pop(frame, e.at, 14);
  const typing = frame < f(e.at) + 14;
  const out = interpolate(frame, [f(e.until) - 6, f(e.until)], [1, 0], clamp);
  return (
    <div dir="rtl" style={{position: 'absolute', left: 90, right: 90, top: 236, opacity: out, transform: `translateY(${(1 - p) * -60}px) scale(${0.85 + 0.15 * p})`}}>
      <div style={{background: look === 'gold' ? 'rgba(18,18,22,0.92)' : 'rgba(255,255,255,0.96)', border: look === 'gold' ? `2.5px solid ${GOLD}` : 'none', borderRadius: 28, padding: '16px 22px', boxShadow: '0 20px 50px rgba(0,0,0,0.6)', fontFamily: IGF}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8}}>
          <div style={{width: 44, height: 44, borderRadius: 22, backgroundImage: GOLD_GRAD, display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 900, color: '#111', fontFamily: HE, fontSize: 22}}>B</div>
          <div style={{fontFamily: HE, fontWeight: 800, fontSize: 26, color: look === 'gold' ? '#fff' : '#111'}}>{e.from}</div>
          <div style={{marginInlineStart: 'auto', fontSize: 20, color: '#888'}}>עכשיו</div>
        </div>
        <div style={{fontFamily: HE, fontWeight: 600, fontSize: 36, lineHeight: 1.25, color: look === 'gold' ? '#fff' : '#111'}}>
          {typing ? <span style={{letterSpacing: 6, color: '#999'}}>{'•'.repeat(1 + (Math.floor(frame / 4) % 3))}</span> : e.text}
        </div>
      </div>
    </div>
  );
};

// CTA panel on the right wall (gold: gold card; clean: white minimal; cinema: elegant)
const CtaPanel: React.FC<{e: Extract<Ev, {t: 'cta'}>}> = ({e}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  if (frame < f(e.at) || frame >= f(e.until)) return null;
  const p = pop(frame, e.at, 14);
  const bob = Math.sin(frame / 4) * 8;
  const shimmer = ((frame % 60) / 60) * 300;
  const gold = look === 'gold';
  const cin = look === 'cinema';
  const frameStyle: React.CSSProperties = gold
    ? {padding: 6, backgroundImage: GOLD_GRAD, backgroundSize: '300% 300%', backgroundPosition: `${shimmer}% 50%`, borderRadius: 28, boxShadow: '0 0 50px rgba(233,196,106,0.5), 0 30px 60px rgba(0,0,0,0.7)'}
    : cin ? {padding: 1.5, background: 'rgba(217,199,160,0.7)', borderRadius: 6} : {padding: 3, background: '#fff', borderRadius: 26, boxShadow: '0 30px 60px rgba(0,0,0,0.6)'};
  const inner: React.CSSProperties = gold
    ? {borderRadius: 22, border: '3px solid #fff', background: 'radial-gradient(circle at 50% 25%, rgba(233,196,106,0.3), rgba(11,11,15,0) 60%), #0b0b0f'}
    : cin ? {borderRadius: 5, background: 'rgba(8,8,10,0.82)'} : {borderRadius: 23, background: '#0d0d0f'};
  const accent = gold ? GOLD : cin ? '#d9c7a0' : '#FFE800';
  return (
    <div dir="rtl" style={{position: 'absolute', left: CARD.left, top: CARD.top, width: CARD.w, height: CARD.h, transform: `translateX(${(1 - p) * 200}px) rotate(${gold ? 2 : 0}deg)`, opacity: p}}>
      <div style={{position: 'absolute', inset: 0, ...frameStyle}}>
        <div style={{position: 'absolute', inset: gold ? 6 : cin ? 1.5 : 3, ...inner, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 16, padding: 18}}>
          {e.logo ? <Img src={staticFile(e.logo)} style={{width: 140, opacity: 0.95}} /> : null}
          <div style={{color: '#fff', fontFamily: HE, fontWeight: cin ? 300 : 700, letterSpacing: cin ? 5 : 0, fontSize: 26}}>{e.kicker}</div>
          <div style={{fontFamily: HE, fontWeight: cin ? 300 : 900, fontSize: cin ? 64 : 76, lineHeight: 1, color: gold ? 'transparent' : '#fff', backgroundImage: gold ? GOLD_GRAD : undefined, WebkitBackgroundClip: gold ? 'text' : undefined, letterSpacing: cin ? 4 : 0}}>{e.title}</div>
          {e.rows.map((r, i) => {
            const q = pop(frame, r.at, 13);
            return (
              <div key={i} style={{transform: `scale(${q})`, opacity: q, display: 'flex', alignItems: 'center', gap: 10, background: 'rgba(255,255,255,0.06)', border: `1.5px solid ${gold ? 'rgba(233,196,106,0.6)' : 'rgba(255,255,255,0.3)'}`, borderRadius: cin ? 4 : 16, padding: '6px 16px', minWidth: 230, justifyContent: 'center'}}>
                <span style={{fontFamily: NUM, fontSize: 44, color: accent, lineHeight: 1, direction: 'ltr'}}>{r.big}</span>
                <span style={{color: '#fff', fontFamily: HE, fontWeight: cin ? 400 : 800, fontSize: 24, lineHeight: 1.1}}>{r.small}</span>
              </div>
            );
          })}
          {(() => {
            const q = pop(frame, e.buttonAt, 12);
            return (
              <div style={{transform: `scale(${q})`, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, marginTop: 4}}>
                <div style={{background: gold ? undefined : accent, backgroundImage: gold ? GOLD_GRAD : undefined, borderRadius: cin ? 4 : 999, padding: '8px 24px 10px', color: '#111', fontFamily: HE, fontWeight: 900, fontSize: 28, border: gold ? '3px solid #fff' : 'none'}}>{e.button}</div>
                <svg width="46" height="46" viewBox="0 0 24 24" style={{transform: `translateY(${bob}px)`}}><path d="M12 4v14M5 12l7 7 7-7" stroke={accent} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </div>
            );
          })()}
        </div>
      </div>
    </div>
  );
};

// ---------- cinema finishing: letterbox + grain ----------
export const CinemaFinish: React.FC = () => {
  const frame = useCurrentFrame();
  if (useLook() !== 'cinema') return null;
  const seed = frame % 7;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width="1080" height="1920" style={{position: 'absolute', inset: 0, opacity: 0.09, mixBlendMode: 'overlay'}}>
        <filter id={`g${seed}`}><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed={seed} /></filter>
        <rect width="1080" height="1920" filter={`url(#g${seed})`} />
      </svg>
      <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 120, background: '#000'}} />
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 120, background: '#000'}} />
    </AbsoluteFill>
  );
};


// ---------- the age-4 photo: a polaroid playing like a 90s VHS, then a scan line rebuilds it crisp ("AI") ----------
const PHOTO = {left: 716, top: 292, w: 336, h: 518, pad: 14, bottom: 82};
const ChildPhoto: React.FC<{e: Extract<Ev, {t: 'photo'}>}> = ({e}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  const inF = f(e.at), endF = f(e.until), rv = f(e.reveal);
  if (frame < inF || frame >= endF) return null;
  const gold = look === 'gold', cin = look === 'cinema';
  const p = spring({frame: frame - inF, fps: 25, config: {damping: 15, stiffness: 110, mass: 0.9}});
  const tilt = gold ? -2.5 + (1 - p) * -6 : 0;
  const tx = (1 - p) * 160;
  const crt = interpolate(frame, [inF + 4, inF + 10], [0.012, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const crtLine = interpolate(frame, [inF + 3, inF + 6, inF + 12], [0, 1, 0], clamp);
  const kb = 1 + 0.07 * interpolate(frame, [inF, endF], [0, 1], clamp);
  const scan = interpolate(frame, [rv, rv + 20], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const scanOn = frame >= rv && frame < rv + 22;
  const jitter = frame < rv ? (random(`j${frame}`) - 0.5) * 2.2 : 0;
  const chip = pop(frame, e.reveal + 0.8, 12);
  const iw = PHOTO.w - 2 * PHOTO.pad, ih = PHOTO.h - PHOTO.pad - PHOTO.bottom;
  const imgStyle: React.CSSProperties = {position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${kb})`, transformOrigin: '50% 38%'};
  const paper = cin ? '#ece4d4' : '#f7f3ea';
  const border = gold ? `2px solid ${GOLD}` : cin ? '1px solid rgba(217,199,160,0.9)' : 'none';
  const glow = gold ? '0 0 46px rgba(233,196,106,0.45), 0 30px 70px rgba(0,0,0,0.75)' : '0 30px 70px rgba(0,0,0,0.75)';
  return (
    <div style={{position: 'absolute', left: PHOTO.left, top: PHOTO.top, width: PHOTO.w, height: PHOTO.h, transform: `translateX(${tx}px) rotate(${tilt}deg)`, opacity: Math.min(1, p * 1.5)}}>
      <div style={{position: 'absolute', inset: 0, background: paper, borderRadius: cin ? 2 : 6, border, boxShadow: glow}} />
      <div style={{position: 'absolute', left: PHOTO.pad, top: PHOTO.pad, width: iw, height: ih, overflow: 'hidden', background: '#05070a'}}>
        <div style={{position: 'absolute', inset: 0, transform: `scaleY(${crt}) translateX(${jitter}px)`}}>
          {/* 90s tape look */}
          <Img src={staticFile(e.img)} style={{...imgStyle, filter: 'sepia(0.5) saturate(0.65) contrast(1.08) brightness(0.92) blur(0.6px)'}} />
          <div style={{position: 'absolute', inset: 0, background: 'repeating-linear-gradient(0deg, rgba(0,0,0,0.22) 0px, rgba(0,0,0,0.22) 1px, rgba(0,0,0,0) 2px, rgba(0,0,0,0) 4px)'}} />
          <div style={{position: 'absolute', left: 0, right: 0, top: `${(frame * 7) % 130 - 15}%`, height: 14, background: 'rgba(255,255,255,0.10)', filter: 'blur(3px)'}} />
          <div style={{position: 'absolute', left: 12, top: 10, color: '#fff', fontFamily: NUM, fontSize: 20, letterSpacing: 1, textShadow: '0 0 6px rgba(0,0,0,0.9)', opacity: frame < rv ? (Math.floor(frame / 12) % 2 ? 1 : 0.75) : 0}}>▶ PLAY</div>
          <div style={{position: 'absolute', right: 12, bottom: 10, color: '#fff', fontFamily: NUM, fontSize: 18, textShadow: '0 0 6px rgba(0,0,0,0.9)', opacity: frame < rv ? 0.9 : 0}}>SP 0:00:04</div>
          {/* rebuilt with AI: crisp full colour, revealed by a scan line */}
          <div style={{position: 'absolute', inset: 0, clipPath: `inset(0 0 ${(1 - scan) * 100}% 0)`}}>
            <Img src={staticFile(e.img)} style={imgStyle} />
          </div>
          {scanOn ? <div style={{position: 'absolute', left: -10, right: -10, top: `calc(${scan * 100}% - 3px)`, height: 6, background: gold ? GOLD : '#fff', boxShadow: `0 0 24px 8px ${gold ? 'rgba(233,196,106,0.85)' : 'rgba(255,255,255,0.8)'}`}} /> : null}
        </div>
        <div style={{position: 'absolute', left: 0, right: 0, top: '50%', height: 3, marginTop: -1.5, background: '#fff', boxShadow: '0 0 30px 10px rgba(255,255,255,0.9)', opacity: crtLine}} />
      </div>
      <div dir="rtl" style={{position: 'absolute', left: 0, right: 0, bottom: 18, textAlign: 'center', color: '#2a2622', fontFamily: HE, fontWeight: cin ? 400 : 700, fontSize: 30, letterSpacing: cin ? 3 : 0}}>{e.caption}</div>
      <div dir="rtl" style={{position: 'absolute', top: -24, right: 14, transform: `scale(${chip})`, transformOrigin: '100% 50%', opacity: frame >= f(e.reveal + 0.8) ? 1 : 0, background: gold ? 'rgba(10,10,12,0.94)' : cin ? 'rgba(8,8,10,0.92)' : '#fff', border: gold ? `2.5px solid ${GOLD}` : cin ? '1px solid rgba(217,199,160,0.9)' : 'none', borderRadius: cin ? 3 : 999, padding: '5px 18px 7px', color: gold ? '#fff' : cin ? '#f3ead8' : '#111', fontFamily: HE, fontWeight: cin ? 400 : 800, letterSpacing: cin ? 3 : 0, fontSize: 24, whiteSpace: 'nowrap', boxShadow: '0 8px 24px rgba(0,0,0,0.5)'}}>{e.chip}</div>
    </div>
  );
};

export const BRollView: React.FC<{b: BRoll}> = ({b}) => {
  const frame = useCurrentFrame();
  const n = Math.max(1, f(b.dur));
  const sc = 1 + 0.045 * (frame / n);
  return (
    <AbsoluteFill style={{overflow: 'hidden', background: '#000'}}>
      <OffthreadVideo src={staticFile(b.src)} muted startFrom={f(b.from ?? 0)} style={{width: 1080, height: 1920, objectFit: 'cover', transform: `scale(${sc})`}} />
    </AbsoluteFill>
  );
};

export const PieceView: React.FC<{p: Piece}> = ({p}) => (
  <AbsoluteFill>
    {p.plate ? <OffthreadVideo src={staticFile(p.plate)} muted style={{width: 1080, height: 1920}} /> : null}
    <Dust />
    {p.events.map((e, i) => {
      if (e.t === 'full') return <FullInsert key={i} e={e} />;
      if (e.t === 'head') return <Head key={i} info={e.lines.some((l) => l.k === 'num' || l.k === 'count')} at={e.at} until={e.until} x={e.x ?? 540} top={e.top} slam={e.slam}>{e.lines.map((l, j) => <LineView key={j} l={l} />)}</Head>;
      if (e.t === 'chat') return <Chat key={i} e={e} />;
      if (e.t === 'cta') return <CtaPanel key={i} e={e} />;
      if (e.t === 'igcard') return (
        <Card key={i} inT={e.at} outT={e.until} tilt={-2} exit="fall" jolt={e.jolt} label={e.label}>
          {e.clips.map((c, j) => c.img ? <KenBurns key={j} src={c.img} at={c.at} dur={c.dur} pos="50% 50%" /> : <Clip key={j} src={c.src!} at={c.at} from={c.from ?? 0} dur={c.dur} />)}
          {e.ig ? <IGOverlay {...e.ig} /> : null}
        </Card>
      );
      if (e.t === 'photo') return <ChildPhoto key={i} e={e} />;
      if (e.t === 'flash') return <Flash key={i} at={e.at} />;
      if (e.t === 'sweep') return <Sweep key={i} at={e.at} />;
      if (e.t === 'burst') return <Burst key={i} at={e.at} cx={e.x} cy={e.y} />;
      return null;
    })}
    <Audio src={staticFile(p.wav)} />
  </AbsoluteFill>
);
