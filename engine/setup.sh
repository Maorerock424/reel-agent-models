#!/bin/bash
# Copies the engine out of the skill folder into a writable place and installs what it needs.
# usage: bash setup.sh      (then work from /home/claude/reel)
set -e
SRC=$(cd "$(dirname "$0")" && pwd)
R=/home/claude/reel
D=/home/claude/dl
MODELS=https://github.com/Maorerock424/reel-agent-models   # public; github.com is reachable from Claude's sandbox
mkdir -p $R && cp -r "$SRC"/. $R/ && mkdir -p $R/work $R/remotion/public/u $D
pip install --break-system-packages -q faster-whisper onnxruntime opencv-python-headless pillow numpy
(cd $R/remotion && npm install --silent --no-audit --no-fund)
python3 $R/reel.py selftest
set +e

# Two models, no fallbacks (a weaker model writes wrong or badly timed captions):
#   wmodel/he-turbo : Hebrew hearing, ivrit-ai/whisper-large-v3-turbo as CTranslate2 int8 (Apache-2.0, by ivrit.ai)
#   align-he        : word-to-voice aligner, ONNX int8 of imvladikon/wav2vec2-xls-r-300m-lm-hebrew (Apache-2.0)
if [ ! -f $D/wmodel/he-turbo/model.bin ] || [ ! -f $D/align-he/model.onnx ]; then
  [ -d $D/models-src/.git ] || git clone --depth 1 -q $MODELS $D/models-src   # SKILL step 0 may have cloned it already
  bash $D/models-src/assemble.sh $D
  rm -rf $D/models-src
fi
[ -f $D/wmodel/he-turbo/model.bin ] || { echo "HEARING MODEL MISSING"; exit 1; }
[ -f $D/align-he/model.onnx ] || { echo "ALIGNER MISSING"; exit 1; }
echo "ready: $R"
