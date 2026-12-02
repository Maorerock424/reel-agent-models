import React from 'react';
import {Composition} from 'remotion';
import {Student, StudentProps} from './Student';

const defaults: StudentProps = {look: 'gold', piece: {plate: 'plate.mp4', wav: 'voice.wav', frames: 250, events: []}};

export const RemotionRoot: React.FC = () => (
  <Composition id="Student" component={Student as any} durationInFrames={250} fps={25} width={1080} height={1920} defaultProps={defaults as any}
    calculateMetadata={({props}) => ({durationInFrames: (props as any).piece.frames})} />
);
