import React from 'react';
import {
  AbsoluteFill, Audio, OffthreadVideo, Sequence, Img, staticFile,
  useCurrentFrame, useVideoConfig, interpolate, spring, Easing, delayRender, continueRender, random,
} from 'remotion';

export type Look = 'gold' | 'clean' | 'cinema';
export const LookCtx = React.createContext<Look>('gold');
export const MuteCtx = React.createContext<[number, number][]>([]);
// true when the body plays inside a Variant (hook before it): no opener flash, calmer transitions
export const InVariant = React.createContext(false);
// false for the hidden tail copy used under a dissolve (picture only)
export const ReelAudio = React.createContext(true);
export const useLook = () => React.useContext(LookCtx);
const FPS = 25;
export const f = (t: number) => Math.round(t * FPS);
export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

export const GOLD = '#E9C46A';
export const GOLD_GRAD = 'linear-gradient(120deg,#7a5618 0%,#e9c46a 18%,#fff4cf 28%,#e9c46a 38%,#b8862b 58%,#f7e3a1 76%,#7a5618 100%)';
export const HE = "'Heebo', sans-serif";
export const NUM = "'RubikBlack', sans-serif";
export const IGF = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif";

export const useFonts = () => {
  const [h] = React.useState(() => delayRender('fonts'));
  React.useEffect(() => {
    const a = new FontFace('Heebo', `url(${staticFile('heebo.woff2')}) format('woff2')`, {weight: '100 900'});
    const b = new FontFace('RubikBlack', `url(${staticFile('rubik900.ttf')})`);
    // Open Sans ExtraBold (the KOLNOA sales-deck headline font), Hebrew + Latin subsets
    const c = new FontFace('OpenSansXB', `url(${staticFile('fonts/open-sans-hebrew-800-normal.woff2')}) format('woff2')`, {weight: '800', unicodeRange: 'U+0307-0308, U+0590-05FF, U+200C-2010, U+20AA, U+25CC, U+FB1D-FB4F'});
    const d = new FontFace('OpenSansXB', `url(${staticFile('fonts/open-sans-latin-800-normal.woff2')}) format('woff2')`, {weight: '800', unicodeRange: 'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD'});
    Promise.all([a.load(), b.load(), c.load(), d.load()]).then((fs) => {
      fs.forEach((x) => (document as any).fonts.add(x));
      continueRender(h);
    });
  }, [h]);
};

export const pop = (frame: number, at: number, damping = 11) => spring({frame: frame - f(at), fps: FPS, config: {damping, stiffness: 170, mass: 0.7}});

// ---------- layout (plate coords: head x 409-677, y 466-926; headroom y 230-445; left wall x 24-384) ----------
export const CARD = {left: 716, top: 300, w: 336, h: 598};

// ---------- shake helper for overlay hits ----------
const HITS = [1.83, 9.68, 13.12, 16.64, 18.44, 19.72, 22.98, 30.34, 35.98];
const shakeAt = (frame: number) => {
  let x = 0, y = 0;
  for (const h of HITS) {
    const d = frame - f(h);
    if (d >= 0 && d < 8) {
      const a = (1 - d / 8) * 14;
      x += (random(`sx${h}${d}`) - 0.5) * 2 * a;
      y += (random(`sy${h}${d}`) - 0.5) * 2 * a;
    }
  }
  return {x, y};
};

// ---------- speaker plate (graded, reframed, healed) ----------
export const Speaker: React.FC = () => {
  const frame = useCurrentFrame();
  // dramatic breathing light on the drop
  const dark = useLook() === 'gold' ? interpolate(frame, [f(22.9), f(22.98), f(23.6), f(24.4)], [0, 0.45, 0.2, 0], clamp) : 0;
  return (
    <AbsoluteFill style={{backgroundColor: '#000'}}>
      <OffthreadVideo src={staticFile('plate.mp4')} muted style={{width: 1080, height: 1920}} />
      <AbsoluteFill style={{background: '#000', opacity: dark}} />
    </AbsoluteFill>
  );
};

// ---------- gold dust ----------
// floating particles: undefined = gold look only (original behaviour), true = every look, false = off
export const DustOn = React.createContext<boolean | undefined>(undefined);
export const Dust: React.FC = () => {
  const frame = useCurrentFrame();
  const look = useLook();
  const on = React.useContext(DustOn);
  const parts = React.useMemo(() => new Array(46).fill(0).map((_, i) => ({
    x: random(`x${i}`) * 1080, y: random(`y${i}`) * 1920, s: 2 + random(`s${i}`) * 5, v: 0.4 + random(`v${i}`) * 1.4, ph: random(`p${i}`) * 6.28, o: 0.25 + random(`o${i}`) * 0.55,
  })), []);
  if (on === false || (on === undefined && look !== 'gold')) return null;
  const col = look === 'gold' ? '#ffe3a0' : look === 'cinema' ? '#f3ead8' : '#fff7d6';
  const glow = look === 'gold' ? '#e9c46a' : look === 'cinema' ? '#d9c7a0' : '#ffe9a8';
  return (
    <AbsoluteFill style={{mixBlendMode: 'screen', pointerEvents: 'none'}}>
      {parts.map((p, i) => {
        const y = ((p.y - frame * p.v * 2.2) % 1920 + 1920) % 1920;
        const x = p.x + Math.sin(frame / 30 + p.ph) * 18;
        const tw = 0.6 + 0.4 * Math.sin(frame / 9 + p.ph);
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: p.s, height: p.s, borderRadius: p.s, background: col, opacity: p.o * tw, boxShadow: `0 0 ${p.s * 3}px ${glow}`}} />;
      })}
    </AbsoluteFill>
  );
};

// ---------- light sweep across the frame (section changes) ----------
export const Sweep: React.FC<{at: number; dur?: number}> = ({at, dur = 0.5}) => {
  const frame = useCurrentFrame();
  if (useLook() !== 'gold') return null;
  const p = interpolate(frame, [f(at) - 3, f(at + dur)], [0, 1], clamp);
  if (p <= 0 || p >= 1) return null;
  const x = -900 + p * 2900;
  return (
    <AbsoluteFill style={{mixBlendMode: 'screen', pointerEvents: 'none', overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: x, top: -400, width: 520, height: 2800, transform: 'rotate(18deg)', background: 'linear-gradient(90deg, rgba(255,230,160,0) 0%, rgba(255,230,160,0.55) 45%, rgba(255,250,230,0.9) 50%, rgba(255,230,160,0.55) 55%, rgba(255,230,160,0) 100%)', filter: 'blur(18px)'}} />
    </AbsoluteFill>
  );
};

export const Flash: React.FC<{at: number; strength?: number}> = ({at, strength = 0.55}) => {
  const frame = useCurrentFrame();
  if (useLook() !== 'gold') return null;
  const o = interpolate(frame, [f(at) - 1, f(at), f(at) + 6], [0, strength, 0], clamp);
  if (o <= 0) return null;
  return <AbsoluteFill style={{background: 'radial-gradient(circle at 50% 35%, #fff4cf 0%, rgba(233,196,106,0.55) 40%, rgba(0,0,0,0) 80%)', opacity: o, mixBlendMode: 'screen'}} />;
};

// rays from the top on the drop
export const Rays: React.FC<{at: number; until: number}> = ({at, until}) => {
  const frame = useCurrentFrame();
  if (useLook() !== 'gold') return null;
  const o = interpolate(frame, [f(at), f(at) + 4, f(until) - 10, f(until)], [0, 0.6, 0.35, 0], clamp);
  if (o <= 0) return null;
  const rot = (frame - f(at)) * 0.35;
  return (
    <AbsoluteFill style={{mixBlendMode: 'screen', opacity: o, overflow: 'hidden'}}>
      <div style={{position: 'absolute', left: 540 - 1400, top: 300 - 1400, width: 2800, height: 2800, transform: `rotate(${rot}deg)`,
        background: 'repeating-conic-gradient(from 0deg at 50% 50%, rgba(255,226,150,0.32) 0deg 4deg, rgba(0,0,0,0) 4deg 16deg)',
        WebkitMaskImage: 'radial-gradient(circle at 50% 50%, rgba(0,0,0,0.9) 0%, rgba(0,0,0,0) 45%)', maskImage: 'radial-gradient(circle at 50% 50%, rgba(0,0,0,0.9) 0%, rgba(0,0,0,0) 45%)'}} />
    </AbsoluteFill>
  );
};

// ---------- card with 3D flip in / out ----------
type Exit = 'flip' | 'fall';
export const FullCut: React.FC<{inT: number; endT: number; children: React.ReactNode}> = ({inT, endT, children}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  const inF = f(inT), endF = f(endT);
  if (frame < inF || frame >= endF) return null;
  const p = (frame - inF) / Math.max(1, endF - inF);
  const cin = look === 'cinema';
  const op = cin ? interpolate(frame, [inF, inF + 7, endF - 7, endF], [0, 1, 1, 0], clamp) : 1;
  const push = cin ? 1 + 0.06 * p : 1 + 0.025 * p;
  const SC = (1080 / CARD.w) * push;
  return (
    <AbsoluteFill style={{opacity: op, overflow: 'hidden', background: '#000'}}>
      <div style={{position: 'absolute', left: (1080 - CARD.w * SC) / 2, top: (1920 - CARD.h * SC) / 2, width: CARD.w, height: CARD.h, transform: `scale(${SC})`, transformOrigin: '0 0', overflow: 'hidden'}}>{children}</div>
    </AbsoluteFill>
  );
};

// clean / cinema: the same framed vertical rectangle beside the speaker, calmer motion, no tilt
export const FlatCard: React.FC<{inT: number; outT: number; label?: string; children: React.ReactNode}> = ({inT, outT, label, children}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  const inF = f(inT), outF = f(outT);
  if (frame < inF || frame >= outF) return null;
  const cin = look === 'cinema';
  const pin = interpolate(frame, [inF, inF + (cin ? 14 : 11)], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const pout = interpolate(frame, [outF - 8, outF], [0, 1], {...clamp, easing: Easing.in(Easing.cubic)});
  const tx = (1 - pin) * (cin ? 40 : 110) + pout * 40;
  const op = Math.min(pin * 1.4, 1) * (1 - pout);
  const border = cin ? '1.5px solid rgba(217,199,160,0.9)' : '4px solid #fff';
  const radius = cin ? 4 : 24;
  return (
    <div style={{position: 'absolute', left: CARD.left, top: CARD.top, width: CARD.w, height: CARD.h, opacity: op, transform: `translateX(${tx}px)`}}>
      <div style={{position: 'absolute', inset: 0, borderRadius: radius, border, overflow: 'hidden', background: '#0b0b0f', boxShadow: '0 30px 70px rgba(0,0,0,0.7)'}}>{children}</div>
      {label ? (
        <div dir="rtl" style={{position: 'absolute', top: -22, right: 16, background: cin ? 'rgba(8,8,10,0.92)' : '#fff', border: cin ? '1px solid rgba(217,199,160,0.9)' : 'none', borderRadius: cin ? 3 : 999, padding: '5px 16px 7px', color: cin ? '#f3ead8' : '#111', fontFamily: HE, fontWeight: cin ? 400 : 800, letterSpacing: cin ? 3 : 0, fontSize: 23, whiteSpace: 'nowrap', boxShadow: '0 8px 24px rgba(0,0,0,0.5)'}}>{label}</div>
      ) : null}
    </div>
  );
};

export const Card: React.FC<{inT: number; outT: number; label?: string; children: React.ReactNode; tilt?: number; exit?: Exit; jolt?: number; fullUntil?: number}> = ({inT, outT, label, children, tilt = 2, exit = 'flip', jolt, fullUntil}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const look = useLook();
  if (look !== 'gold') return <FlatCard inT={inT} outT={outT} label={label}>{children}</FlatCard>;
  const inF = f(inT), outF = f(outT);
  if (frame < inF || frame >= outF) return null;
  const lf = frame - inF;
  const p = spring({frame: lf, fps, config: {damping: 14, stiffness: 120, mass: 0.9}});
  const ry = (1 - p) * -95;
  let tx = (1 - p) * 140, ty = 0, rz = tilt, op = 1, ry2 = 0;
  if (exit === 'flip') {
    const e = interpolate(frame, [outF - 7, outF], [0, 1], {...clamp, easing: Easing.in(Easing.cubic)});
    ry2 = e * 95; tx += e * 120;
  } else {
    const e = interpolate(frame, [outF - 18, outF], [0, 1], clamp);
    ty = e * e * 1700; rz += e * e * 55; tx += e * 80;
  }
  if (jolt !== undefined) {
    const d = frame - f(jolt);
    if (d >= 0 && d < 14) ty -= Math.sin((d / 14) * Math.PI) * 60;
  }
  const bob = Math.sin(frame / 17) * 6;
  const shimmer = ((frame % 60) / 60) * 300;
  const glare = interpolate(lf, [4, 22], [-120, 520], clamp);
  const chipP = spring({frame: lf - 8, fps, config: {damping: 12, stiffness: 160}});
  return (
    <div style={{position: 'absolute', left: CARD.left, top: CARD.top, width: CARD.w, height: CARD.h, perspective: 1300, opacity: op}}>
      <div style={{position: 'absolute', inset: 0, transform: `translate(${tx}px, ${ty + bob}px) rotateY(${ry + ry2}deg) rotate(${rz}deg)`, transformOrigin: '50% 50%'}}>
        <div style={{position: 'absolute', inset: 0, borderRadius: 28, padding: 6, backgroundImage: GOLD_GRAD, backgroundSize: '300% 300%', backgroundPosition: `${shimmer}% 50%`, boxShadow: '0 0 50px rgba(233,196,106,0.5), 0 34px 70px rgba(0,0,0,0.75)'}}>
          <div style={{position: 'absolute', inset: 6, borderRadius: 22, border: '3px solid #fff', overflow: 'hidden', background: '#0b0b0f'}}>
            {children}
            <div style={{position: 'absolute', top: -200, left: glare, width: 110, height: 1100, transform: 'rotate(22deg)', background: 'linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,0.45), rgba(255,255,255,0))', mixBlendMode: 'screen'}} />
          </div>
        </div>
        {label ? (
          <div dir="rtl" style={{position: 'absolute', top: -24, right: 18, transform: `scale(${chipP})`, transformOrigin: '100% 50%', background: 'rgba(10,10,12,0.92)', border: `2.5px solid ${GOLD}`, borderRadius: 999, padding: '5px 18px 7px', color: '#fff', fontFamily: HE, fontWeight: 800, fontSize: 24, display: 'flex', alignItems: 'center', gap: 9, whiteSpace: 'nowrap', boxShadow: '0 8px 24px rgba(0,0,0,0.5)'}}>
            <span style={{width: 10, height: 10, borderRadius: 5, background: GOLD, boxShadow: `0 0 10px ${GOLD}`}} />
            {label}
          </div>
        ) : null}
      </div>
    </div>
  );
};

export const Clip: React.FC<{src: string; at: number; from?: number; dur: number}> = ({src, at, from = 0, dur}) => (
  <Sequence from={f(at)} durationInFrames={f(dur)} layout="none">
    <AbsoluteFill>
      <OffthreadVideo src={staticFile(src)} muted startFrom={f(from)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
    </AbsoluteFill>
  </Sequence>
);

export const KenBurns: React.FC<{src: string; at: number; dur: number; pos: string; z0?: number; z1?: number}> = ({src, at, dur, pos, z0 = 1.04, z1 = 1.18}) => {
  const frame = useCurrentFrame();
  if (frame < f(at) || frame >= f(at + dur)) return null;
  const z = interpolate(frame, [f(at), f(at + dur)], [z0, z1], clamp);
  return (
    <AbsoluteFill>
      <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: pos, transform: `scale(${z})`, transformOrigin: pos}} />
    </AbsoluteFill>
  );
};

// ---------- Instagram overlay ----------
const Icon: React.FC<{d: string}> = ({d}) => (<svg width="24" height="24" viewBox="0 0 24 24"><path d={d} fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" /></svg>);
const HEART = 'M12 20.5s-7.5-4.6-9.3-9.2C1.5 8 3.6 4.8 6.9 4.8c2 0 3.5 1.1 5.1 3 1.6-1.9 3.1-3 5.1-3 3.3 0 5.4 3.2 4.2 6.5-1.8 4.6-9.3 9.2-9.3 9.2z';
const BUBBLE = 'M20.7 16.5A9 9 0 1 0 17.5 20l3.7 1-0.5-4.5z';
const REPOST = 'M4 9V7.5A2.5 2.5 0 0 1 6.5 5H18l-3-3M20 15v1.5a2.5 2.5 0 0 1-2.5 2.5H6l3 3';
const SEND = 'M22 3 9.2 10.1M22 3l-7 18-4-8-8-4 19-6z';
export const IGOverlay: React.FC<{avatar: string; handle: string; verified?: boolean; stats?: [string, string, string, string]}> = ({avatar, handle, verified, stats}) => (
  <AbsoluteFill style={{fontFamily: IGF, color: '#fff'}}>
    <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,0.35) 0%, rgba(0,0,0,0) 14%, rgba(0,0,0,0) 62%, rgba(0,0,0,0.7) 100%)'}} />
    <div style={{position: 'absolute', top: 14, left: 16, fontWeight: 700, fontSize: 22}}>Reels</div>
    <div style={{position: 'absolute', left: 14, bottom: 20, display: 'flex', alignItems: 'center', gap: 8}}>
      <Img src={staticFile(avatar)} style={{width: 32, height: 32, borderRadius: 16, border: '1.5px solid #fff', objectFit: 'cover'}} />
      <span style={{fontWeight: 700, fontSize: 16}}>{handle}</span>
      {verified ? (<svg width="15" height="15" viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="#3897f0" /><path d="M7 12.5l3.2 3L17 9" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" /></svg>) : null}
      <span style={{border: '1.5px solid rgba(255,255,255,0.8)', borderRadius: 7, padding: '1px 8px 2px', fontSize: 13, fontWeight: 600}}>Follow</span>
    </div>
    {stats ? (
      <div style={{position: 'absolute', right: 10, bottom: 66, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 11, fontSize: 13, fontWeight: 600, textShadow: '0 1px 4px rgba(0,0,0,0.6)'}}>
        {[HEART, BUBBLE, REPOST, SEND].map((d, i) => (<div key={i} style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2}}><Icon d={d} /><span>{stats[i]}</span></div>))}
      </div>
    ) : null}
  </AbsoluteFill>
);

// ---------- headroom kinetic titles (above the head, y 230-445) ----------
export const Head: React.FC<{at: number; until: number; x?: number; top?: number; children: React.ReactNode; slam?: boolean; info?: boolean}> = ({at, until, x: x0 = 540, top = 228, children, slam: slam0, info}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  const x = x0;
  const slam = look === 'gold' ? slam0 : false;
  // clean / cinema: only titles that add information the subtitles don't (numbers, names of shows)
  if (look !== 'gold' && !info) return null;
  if (frame < f(at) - 1 || frame >= f(until)) return null;
  const p = slam ? spring({frame: frame - f(at), fps: FPS, config: {damping: 12, stiffness: 240, mass: 0.6}}) : pop(frame, at, 13);
  const sc = slam ? 1.9 - 0.9 * p : 0.7 + 0.3 * p;
  const e = interpolate(frame, [f(until) - 5, f(until)], [1, 0], clamp);
  const blur = slam ? (1 - p) * 10 : 0;
  return (
    <div dir="rtl" style={{position: 'absolute', left: x - 380, width: 760, top, height: 220, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'flex-end', paddingBottom: 8}}>
      <div style={{transform: `scale(${sc})`, opacity: Math.min(1, p * 1.6) * e, filter: `blur(${blur}px)`, display: 'flex', flexDirection: 'column', alignItems: 'center', transformOrigin: '50% 80%'}}>{children}</div>
    </div>
  );
};
export const GoldText: React.FC<{size: number; children: React.ReactNode; font?: string; weight?: number}> = ({size, children, font = HE, weight = 900}) => {
  const frame = useCurrentFrame();
  const look = useLook();
  if (look === 'clean') return <span style={{fontFamily: font, fontWeight: 900, fontSize: size * 0.82, lineHeight: 1, color: font === NUM ? '#FFE800' : '#fff', textShadow: '0 4px 24px rgba(0,0,0,0.7)', whiteSpace: 'nowrap', direction: font === NUM ? 'ltr' : 'rtl'}}>{children}</span>;
  if (look === 'cinema') return <span style={{fontFamily: font === NUM ? NUM : HE, fontWeight: font === NUM ? 900 : 300, fontSize: size * (font === NUM ? 0.78 : 0.8), letterSpacing: font === NUM ? 2 : 6, lineHeight: 1.05, color: '#f3ead8', textShadow: '0 2px 30px rgba(0,0,0,0.85)', whiteSpace: 'nowrap', direction: font === NUM ? 'ltr' : 'rtl'}}>{children}</span>;
  const pos = ((frame % 50) / 50) * 300;
  return (
    <span style={{fontFamily: font, fontWeight: weight, fontSize: size, lineHeight: 1, backgroundImage: GOLD_GRAD, backgroundSize: '300% 100%', backgroundPosition: `${pos}% 50%`, WebkitBackgroundClip: 'text', color: 'transparent', filter: 'drop-shadow(0 4px 18px rgba(233,196,106,0.45)) drop-shadow(0 2px 2px rgba(0,0,0,0.8))', whiteSpace: 'nowrap', direction: font === NUM ? 'ltr' : 'rtl'}}>{children}</span>
  );
};
export const Small: React.FC<{children: React.ReactNode; color?: string; size?: number}> = ({children, color = '#fff', size = 34}) => {
  const look = useLook();
  const c = look === 'gold' ? color : look === 'cinema' ? '#d9c7a0' : '#fff';
  const w = look === 'cinema' ? 400 : 800;
  const ls = look === 'cinema' ? 5 : 1;
  return <span style={{fontFamily: HE, fontWeight: w, fontSize: size * (look === 'gold' ? 1 : 0.85), color: c, letterSpacing: ls, textShadow: '0 2px 12px rgba(0,0,0,0.85)', whiteSpace: 'nowrap'}}>{children}</span>;
};
export const CountUp: React.FC<{at: number; to: number; dur?: number; suffix?: string; prefix?: string; size: number}> = ({at, to, dur = 0.7, suffix = '', prefix = '', size}) => {
  const frame = useCurrentFrame();
  const v = interpolate(frame, [f(at), f(at + dur)], [0, to], {...clamp, easing: Easing.out(Easing.cubic)});
  return <GoldText size={size} font={NUM}>{prefix}{Math.round(v).toLocaleString('en-US')}{suffix}</GoldText>;
};

// ---------- left wall (x 24-384, on the shadow side) ----------
export const LeftBox: React.FC<{at: number; until: number; top: number; children: React.ReactNode}> = ({at, until, top, children}) => {
  const frame = useCurrentFrame();
  if (frame < f(at) || frame >= f(until)) return null;
  const p = pop(frame, at);
  const e = interpolate(frame, [f(until) - 6, f(until)], [1, 0], clamp);
  return (
    <div dir="rtl" style={{position: 'absolute', left: 24, top, width: 360, display: 'flex', justifyContent: 'center', transform: `translateX(${(1 - p) * -80}px) scale(${0.6 + 0.4 * p})`, opacity: Math.min(p, e)}}>{children}</div>
  );
};
export const PlayGlyph: React.FC<{size?: number; color?: string}> = ({size = 30, color = '#111'}) => (<svg width={size} height={size} viewBox="0 0 24 24"><path d="M6 4l14 8-14 8z" fill="none" stroke={color} strokeWidth="2.6" strokeLinejoin="round" /></svg>);

export const Burst: React.FC<{at: number; cx: number; cy: number}> = ({at, cx, cy}) => {
  const frame = useCurrentFrame();
  if (useLook() !== 'gold') return null;
  const d = frame - f(at);
  if (d < 0 || d > 30) return null;
  return (
    <AbsoluteFill style={{mixBlendMode: 'screen', pointerEvents: 'none'}}>
      {new Array(36).fill(0).map((_, i) => {
        const ang = random(`ba${at}${i}`) * Math.PI * 2;
        const sp = 14 + random(`bs${at}${i}`) * 26;
        const r = sp * d * (1 - d / 60);
        const sz = 3 + random(`bz${at}${i}`) * 6;
        return <div key={i} style={{position: 'absolute', left: cx + Math.cos(ang) * r, top: cy + Math.sin(ang) * r + d * d * 0.25, width: sz, height: sz, borderRadius: sz, background: '#fff1c4', opacity: 1 - d / 30, boxShadow: `0 0 ${sz * 3}px ${GOLD}`}} />;
      })}
    </AbsoluteFill>
  );
};
