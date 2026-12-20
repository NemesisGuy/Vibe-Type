# Parakeet vs Whisper-small Evaluation — 2026-12-20

Evaluation of NVIDIA Parakeet TDT 0.6B v3 (via speech.cpp GGUF Q8_0) as an
alternative STT engine to whisper.cpp `small`, on this machine
(Windows, GTX 1080 Ti, Ryzen 5 3600).

## Method

Synthetic speech (Kokoro TTS, voice `am_adam`) of three known sentences
(37 words), degraded into four conditions at 16 kHz mono:

- **clean** — dry synthesized speech
- **noise10** — + white noise at 10 dB SNR
- **noise0** — + white noise at 0 dB SNR
- **far** — quiet (−9 dB) + synthetic reverb + 10 dB noise (far-field webcam simulation)

Engines compared (same audio, WER = word error rate vs known reference):

1. `whisper-small` (current default, whisper.cpp, GPU)
2. `whisper+VAD` (Silero VAD via whisper-cli `--vad`)
3. `reuse+whisper` (Nemotron RE-USE enhancement, then whisper)
4. `parakeet` (speech.cpp, Q8_0, raw audio)
5. `parakeet+reuse` (speech.cpp built-in `--enhance re-use`)

Also spot-checked on the user's real enhanced dictation clip from the same day.

## Results

Mean WER over noise10/noise0/far (lower is better), mean wall time per ~9 s clip:

| Engine | Mean WER | Mean time | clean | noise10 | noise0 | far |
|---|---|---|---|---|---|---|
| whisper-small | 18.9% | 8.9 s | 10.8% | 10.8% | 13.5% | 32.4% |
| whisper+VAD | 17.1% | 8.7 s | 10.8% | 10.8% | 10.8% | 29.7% |
| reuse+whisper | 18.9% | 8.8 s | 10.8% | 10.8% | 18.9% | 27.0% |
| **parakeet** | **12.6%** | **0.9 s** | 8.1% | 8.1% | 10.8% | **18.9%** |
| parakeet+reuse | 15.3% | 6.1 s | 8.1% | 5.4% | 13.5% | 27.0% |

Notes:

- Most clean-condition "errors" for every engine are the single tokenization
  difference `riverbank` vs `river bank`.
- RE-USE enhancement did **not** help ASR on these synthetic clips (neutral
  for Whisper, harmful for Parakeet) — consistent with the speech.cpp author's
  own caveat that enhancement can hurt recognition. It may still help on real
  room noise/fan noise; keep it toggleable and A/B on real clips.
- VAD gave Whisper a small improvement in noise (18.9% → 17.1%).
- On the user's real enhanced clip, Parakeet produced
  *"Can you hear the words and I'm saying?"* where Whisper-small had produced
  garbled text in the same session.

## Verdict

**Parakeet (raw, no enhancement) is the better default-quality engine for
this setup**: best WER in the hardest conditions *and* ~10× faster
(0.9 s vs ~9 s per dictation), which also makes the enhance step unnecessary
for speed. Integrated as an opt-in engine (`audio.stt_engine: parakeet`,
Settings → Hardware → STT Engine), defaulting to `whisper` so nothing
changes until the user flips it. Model: `models/asr/parakeet-tdt-0.6B-v3-Q8_0.gguf`
(668 MB, CC-BY-4.0 weights, speech.cpp GGUF layout by sakasegawa) run by the
existing `bin/speech_cpp/speech.exe`. Missing model/binary falls back to
Whisper with a warning.

Caveats: synthetic Kokoro speech + synthetic degradations, one speaker, 37
reference words × 4 conditions — directional evidence, not a benchmark.
Real-recording A/B (user's noisy room, webcam mic) is the deciding test.

## Real-clip spot check (2026-12-20, user's webcam dictation, RE-USE enhanced)

| Engine | Output | Time |
|---|---|---|
| whisper-small | "Thank you for watching." (hallucination) | 11.0 s |
| **parakeet** | **"Can you hear the words and I'm saying?"** (actual speech) | 1.1 s |

On the raw (unenhanced) clip Whisper produced `[MUSIC]` and Parakeet
returned empty — Parakeet benefits most from the enhancement step on real
far-field recordings, opposite to the synthetic result above.
