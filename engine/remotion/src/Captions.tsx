import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';

// Word-pop captions drawn inside the render (no extra encode).
// Same timing and motion as KOLNOA Glow: each word appears on its spoken onset (+1 frame),
// pops 86% -> 106% in 85 ms and settles at 100% by 200 ms, 20 ms fade in, 50 ms fade out,
// earlier words of a phrase stay until the phrase ends. Fixed baseline y=1240, centred on x=540.
//   gold : Rubik Black, white words, key word in a gold gradient with a warm glow
//   deck : Open Sans ExtraBold (the KOLNOA sales deck), white words, key word in the deck's gold, no glow

export type CapWord = {text: string; start: number; gold?: boolean; size?: number};
export type CapGroup = {end: number; words: CapWord[]};
export type CaptionStyle = 'gold' | 'deck';
export type CaptionsProps = {style: CaptionStyle; groups: CapGroup[]};

const FPS = 25;
const DELAY = 1 / FPS;
const fr = (t: number) => Math.ceil((t - 1e-8) * FPS) / FPS; // same rounding as the KOLNOA renderer
const BASELINE = 1240;

const GOLD_TEXT = 'linear-gradient(180deg, #FFF4CC 0%, #F6D77E 42%, #D9A847 70%, #A9772A 100%)';
const DECK_GOLD = 'linear-gradient(180deg, #FBF1D2 0%, #EBCB82 48%, #C79A48 78%, #9E7633 100%)';

const S = {
  gold: {font: "'RubikBlack', sans-serif", weight: 900, base: 84, key: 102, gap: 17, white: '#FFFFFF', grad: GOLD_TEXT, spacing: 0,
    whiteFilter: 'drop-shadow(0 0 10px rgba(255,236,190,0.30)) drop-shadow(0 3px 8px rgba(0,0,0,0.65))',
    keyFilter: 'drop-shadow(0 0 16px rgba(233,196,106,0.55)) drop-shadow(0 3px 8px rgba(0,0,0,0.6))'},
  deck: {font: "'OpenSansXB', sans-serif", weight: 800, base: 80, key: 96, gap: 18, white: '#F7F3EA', grad: DECK_GOLD, spacing: -0.5,
    whiteFilter: 'drop-shadow(0 4px 14px rgba(0,0,0,0.7))',
    keyFilter: 'drop-shadow(0 4px 14px rgba(0,0,0,0.7))'},
};

const popScale = (t: number) => (t < 0.085 ? 0.86 + 0.2 * (t / 0.085) : t < 0.2 ? 1.06 - 0.06 * ((t - 0.085) / 0.115) : 1);

export const Captions: React.FC<CaptionsProps> = ({style, groups}) => {
  const frame = useCurrentFrame();
  const t = frame / FPS;
  const st = S[style];
  const g = groups.find((x) => t >= fr(x.words[0].start) + DELAY - 1e-6 && t < fr(x.end) + DELAY - 1e-6);
  if (!g) return null;
  const end = fr(g.end) + DELAY;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div dir="rtl" style={{position: 'absolute', left: 0, right: 0, top: BASELINE, height: 0, display: 'flex', justifyContent: 'center', alignItems: 'flex-end'}}>
        <div style={{display: 'flex', flexDirection: 'row', alignItems: 'baseline', gap: st.gap, whiteSpace: 'nowrap', transform: 'translateY(0.24em)'}}>
          {g.words.map((w, i) => {
            const on = fr(w.start) + DELAY;
            const local = t - on;
            const vis = local >= -1e-6;
            const sc = vis ? popScale(local) : 0.86;
            const op = !vis ? 0 : Math.min(1, (local + 1 / FPS) / 0.02) * Math.min(1, Math.max(0, (end - t) / 0.05));
            const key = !!w.gold;
            const size = key ? st.key : st.base;
            const common: React.CSSProperties = {fontFamily: st.font, fontWeight: st.weight, fontSize: size, lineHeight: 1, letterSpacing: st.spacing, display: 'inline-block', transform: `scale(${sc})`, transformOrigin: '50% 70%', opacity: op};
            return key ? (
              <span key={i} style={{...common, color: 'transparent', backgroundImage: st.grad, WebkitBackgroundClip: 'text', backgroundClip: 'text', filter: st.keyFilter, paddingBottom: '0.08em'}}>{w.text}</span>
            ) : (
              <span key={i} style={{...common, color: st.white, filter: st.whiteFilter}}>{w.text}</span>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};
