import React from 'react';
import {AbsoluteFill, Img, Sequence, staticFile} from 'remotion';
import {LookCtx, Look, DustOn, useFonts, f} from './Reel';
import {PieceView, BRollView, CinemaFinish, Piece, BRoll} from './Variant';
import {Captions, CaptionsProps} from './Captions';

// One take of the student's own video, dressed in the same layers as Maor's reels.
export type StudentProps = {look: Look; piece: Piece; broll?: BRoll[]; shade?: boolean; dust?: boolean; captions?: CaptionsProps};

export const Student: React.FC<StudentProps> = (p) => {
  useFonts();
  return (
    <LookCtx.Provider value={p.look}>
      <DustOn.Provider value={p.dust}>
        <AbsoluteFill style={{background: p.piece.plate ? '#000' : 'transparent'}}>{/* no plate: a transparent graphics layer that ffmpeg lays over the untouched footage */}
          <PieceView p={p.piece} />
          {(p.broll ?? []).map((b, i) => <Sequence key={i} from={f(b.at)} durationInFrames={f(b.dur)}><BRollView b={b} /></Sequence>)}
          {p.shade ? <Img src={staticFile('shade.png')} style={{position: 'absolute', inset: 0, width: 1080, height: 1920}} /> : null}
          <CinemaFinish />
          {p.captions ? <Captions {...p.captions} /> : null}
        </AbsoluteFill>
      </DustOn.Provider>
    </LookCtx.Provider>
  );
};
