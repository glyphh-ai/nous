# Nous's voice: Kokoro and Piper compared

Nous speaks through `nous_voice`, a program like any other: text in, audio out, the text always with it.

| | Kokoro (kokoro-onnx 0.4.9, kokoro-v1.0 int8) | Piper |
|---|---|---|
| Voice quality | Natural, expressive; 54 voices whose style vectors can be blended into a new one | Clear but flatter; one voice per model file |
| Installs on rrotor (Python 3.13 only) | Yes: wheels for every dependency, pinned with hashes in `requirements.lock` | The MIT build (`piper-tts` 1.2.0) does not: `piper-phonemize` ships wheels for CPython 3.9 to 3.12 only. The maintained build (`piper-tts` 1.3.0) installs |
| Licence | Weights Apache-2.0, `kokoro-onnx` MIT. Phonemes by espeak-ng (GPL-3.0), loaded as a separate library by `espeakng-loader` | 1.3.0 is GPL-3.0-or-later (OHF-Voice/piper1-gpl); voices each under their own licence |
| Model size | 88 MB model + 27 MB voices, fetched once and checked by SHA-256 | 60 MB a medium voice |
| Latency (measured, Apple M-series laptop, CPU) | 5.8 s of speech in 1.1 s; 8.5 s in 1.4 s (about 6× faster than real time) | not measured: it does not install on rrotor's Python |
| Memory (measured) | 640 MB peak resident for the whole process | lower (smaller model) |
| Running cost | CPU only, no API, nothing metered | the same |

**Chosen: Kokoro.** It is the one that installs on rrotor, its weights are Apache-2.0, and its voices blend: Nous's
voice is `bm_fable` × 0.55 + `am_onyx` × 0.45 at 0.96 speed, a voice none of the stock ones is.

**To watch on the hosted micro size** (1 shared CPU, 1 GB): the peak of 640 MB leaves little for anything else
running at the same moment, and a shared CPU is several times slower than the laptop above. The program's limit is
900 MB. If speech is too slow or runs out of memory there, the size is the lever, not the engine.
