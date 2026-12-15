# Professional restoration research and architecture — 2026-12-15

## Scope and decision
The existing browser edition remains a lightweight offline-in-browser option. Full professional processing belongs on the local CPU/GPU, with the public Pages site as a front door. No production audio processing on GitHub Actions. Keep original files immutable; produce a canonical 24-bit or float master before making multiple encodes. Separate technical validation from subjective listening. A clean source is not automatically made better by adding effects.

## Evidence and licensing register
- FFmpeg filters: https://ffmpeg.org/ffmpeg-filters.html — FFT denoising, impulse repair, EQ, loudness/peak analysis; test supported build. https://ffmpeg.org/legal.html — LGPL/GPL depends on build; invoke an installed executable, do not redistribute binaries here.
- iZotope RX: https://www.izotope.com/en/products/rx/features — time-frequency repair and targeted restoration are useful design benchmarks, not code or algorithms to copy.
- Ozone: https://downloads.izotope.com/docs/ozone8/master-assistant/index.html — reference-target curves and source analysis; reference matching should be bounded, not forced.
- Melodyne: https://helpcenter.celemony.com/M5/doc/melodyneStudio5/en/M5tour_AudioAlgorithms — note-level control depends on signal type; use MIDI or reliable transcription. Proprietary; not included.
- Basic Pitch: https://github.com/spotify/basic-pitch and https://arxiv.org/abs/2203.09893 — instrument-agnostic polyphonic pitch transcription, Apache-2.0 project; benchmark on each acoustic instrument before reconstruction; not a general instrument identifier or separation engine.
- Demucs: https://github.com/facebookresearch/demucs — hybrid waveform/spectral separation, MIT source. Model weight permissions must be separately established; no pretrained weights included. Standard stems do not isolate arbitrary instruments reliably.
- librosa: https://github.com/librosa/librosa/blob/main/LICENSE.md — candidate for spectral/chroma/tempo features, permissive source; ambiguous results must be labelled.
- Essentia: https://essentia.upf.edu/documentation.html and https://essentia.upf.edu/models.html — MIR candidate, many MTG weights are CC BY-NC-SA; exclude these from commercial workflow unless licensed.
- ViSQOL: https://github.com/google/visqol — Apache-2.0 source; reference-dependent audio similarity, not proof of musical realism or improvement from a degraded reference.
- LANDR reference mastering: https://support.landr.com/hc/en-us/articles/360049844534-What-is-reference-mastering — comparative tonal and dynamic balance, not melody copying. Proprietary service; not used.
- SciPy ShortTimeFFT: https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.ShortTimeFFT.html — suitable overlap-aware STFT/iSTFT; validate reconstruction before spectral editing. NumPy FFT is implemented for analysis; SciPy is a future processing candidate.
- ITU-R BS.1116: https://www.itu.int/rec/R-REC-BS.1116/ — controlled blind assessment of small audible impairments; subjective quality gate, not a synthetic algorithm score.
- Neural enhancement, acoustic sample licensing and ONNX/PyTorch model deployment: further detailed evaluation required before integration. No external models/samples bundled.

## Chosen initial architecture
1. Analysis: streaming whole-file audio inspection and EBU loudness/true peak; report measurements and suspected defects separately.
2. Planner: conservative, evidence-triggered restoration; protect ambience by default; do not infer instrument identity from one spectral feature.
3. Render: continuous disk-backed processing using FFmpeg; no per-chunk mastering; preserve source duration and sample rate.
4. Independent QA: decode encoded outputs and validate rate/channels/duration/peak; compare measurable defect indicators; fall back if a candidate fails. No artistic quality score.
5. Export: canonical WAV then AAC M4A; independent validation of both.
6. Future modules: persistent job store/checkpoints, reference matching, spectral maps, note/stem-aware reconstruction with explicit permission, listening panel and licensed benchmark corpus. These are not implemented by this research file.

Alternatives: browser-only DSP avoids install but cannot guarantee memory-safe compressed decoding or AAC encoding; a cloud backend incurs storage and compute costs. Local native executable is selected for the full-feature path. Public Pages must never be given unrestricted access to loopback services. No cross-origin local-engine API unless explicit authenticated pairing is implemented.

## Benchmark gates
Use self-generated known clean/degraded pairs; record exact duration, peak, clipping, spectral evidence, CPU/memory and encoded size. Validate one-hour stereo WAV and M4A on actual hardware; four-hour RF64 and compressed input separately. Human matched-loudness listening with legally usable acoustic references remains required before calling output professional. No synthetic numerical test can certify acoustic naturalness.
