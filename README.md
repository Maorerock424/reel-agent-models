# reel-agent-models

Two speech models for Hebrew, packed so an agent sandbox that can only reach `github.com` can fetch them with a plain `git clone`.
Nothing here is original work: both models are redistributed unchanged in content, only converted and split into parts.

| Folder | What it is | Source | License |
|---|---|---|---|
| `he-turbo/` | Whisper large-v3-turbo fine-tuned for Hebrew, converted to CTranslate2 with int8 weights (for `faster-whisper`) | [ivrit-ai/whisper-large-v3-turbo](https://huggingface.co/ivrit-ai/whisper-large-v3-turbo) by ivrit.ai | Apache-2.0 |
| `align-he/` | wav2vec2 XLS-R 300M Hebrew CTC model, exported to ONNX with int8 weights, plus its vocabulary (used for word-to-audio forced alignment) | [imvladikon/wav2vec2-xls-r-300m-lm-hebrew](https://huggingface.co/imvladikon/wav2vec2-xls-r-300m-lm-hebrew) | Apache-2.0 |

## Use

```bash
git clone --depth 1 https://github.com/Maorerock424/reel-agent-models
bash reel-agent-models/assemble.sh /some/folder
# -> /some/folder/wmodel/he-turbo   (faster-whisper: WhisperModel("/some/folder/wmodel/he-turbo", compute_type="int8"))
# -> /some/folder/align-he          (model.onnx + vocab.json, runs with onnxruntime)
```

Each folder holds consecutive 45 MB slices (`part.00`, `part.01`, ...) of a tar archive; `assemble.sh` checks `SHA256SUMS`, joins them and unpacks.

## Credit

All credit for the models goes to their authors, linked above. See `LICENSE` for the Apache License 2.0 under which they are distributed.
