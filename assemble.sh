#!/bin/bash
# Rebuilds the two model folders from the parts in this repository.
# usage: bash assemble.sh <destination>     ->  <destination>/wmodel/he-turbo  and  <destination>/align-he
set -e
HERE=$(cd "$(dirname "$0")" && pwd); DEST=${1:?destination folder}
(cd "$HERE" && sha256sum -c --quiet SHA256SUMS)
mkdir -p "$DEST/wmodel"
cat "$HERE"/he-turbo/part.* | tar -x -C "$DEST/wmodel"
cat "$HERE"/align-he/part.* | tar -x -C "$DEST"
[ -f "$DEST/wmodel/he-turbo/model.bin" ] && [ -f "$DEST/align-he/model.onnx" ] && echo "models ready in $DEST"
