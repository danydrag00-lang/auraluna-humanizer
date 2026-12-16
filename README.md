# Auraluna Music Humanizer — V2.2

**Online browser editor:** https://danydrag00-lang.github.io/auraluna-humanizer/ (when Pages is enabled). **Professional local editor:** http://127.0.0.1:8791/ after starting this repository's server. Ports 8765 and 8766 are reserved for other studio projects. The online edition is not the Python server; advanced automatic correction requires the local edition.

**Two editions:** the GitHub Pages browser studio remains a lightweight PCM WAV editor; the local professional studio runs the automatic analysis, FFmpeg mastering, independent technical checks and simultaneous 24-bit WAV/AAC M4A exports. The automatic engine is currently conservative DSP, not trained neural restoration.

## Professional studio on macOS

For an existing checkout:

```bash
cd auraluna-humanizer
git pull
brew install ffmpeg
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

For a fresh checkout, first run `git clone https://github.com/danydrag00-lang/auraluna-humanizer.git`. Open http://127.0.0.1:8791. Upload a track, click **Automatically Enhance Music**, then download WAV and M4A after verification. The server listens on loopback and requires a same-origin session; do not expose it through a tunnel or port forwarding. It does not accept requests from the Pages origin.

Automatic mode supports FFmpeg-decodable mono/stereo audio or video inputs within 8 GiB and four hours, subject to available disk and hardware. The engine analyses decoded audio (spectral diagnostics use up to 48 kHz), measures integrated LUFS/true peak/LRA, and detects subsonic energy and near-full-scale samples. It does not classify instruments, detect AI authorship, repair clipping waveforms or certify musical naturalness. It trials a conservative subsonic filter only when a measured indicator crosses its threshold; it rejects a failed candidate, preserves a clean spectrum, and uses static gain with peak headroom. M4A AAC is requested at 256 kbps; bitrate and sample rate depend on encoder support. Both output files must pass technical checks before download.

The manual restoration workflow remains available. No model weights or commercial sample assets are installed.

## Research and verification
- [Research and licence register](research/RESEARCH.md)
- Run `python test_professional.py` for the short synthetic regression, or `python test_professional.py --hour` for the full one-hour benchmark (several GB disk space and multiple decoding passes).
- [GitHub Actions smoke test](https://github.com/danydrag00-lang/auraluna-humanizer/actions/workflows/professional-test.yml)
- [Verification evidence](TESTS.md)

**Unimplemented requirements:** persistent/resumable jobs, crash recovery, neural/spectral repair beyond the existing manual filters, reference-audio matching, instrument classification, MIDI and stem transcription/reconstruction, perception-based QA, and persistent preference learning. Four-hour performance and subjective quality are not yet validated. No browser-based M4A export or public backend.

## Earlier manual and browser editions

Local audio restoration website. No paid APIs, cloud uploads, accounts, or JavaScript dependencies.

## Start on macOS
1. Install Python 3.9+ and FFmpeg (including ffprobe). If using Homebrew: `brew install python ffmpeg`.
2. Unzip the project. In Terminal type `cd ` (with a space), drag the extracted `auraluna-humanizer` folder into Terminal, and press Return.
3. Run `python3 server.py`. The browser opens at http://127.0.0.1:8791. Keep Terminal open while using the studio.
4. Stop with Ctrl+C. If the port is busy, run `python3 server.py --port 8792`.

Windows/Linux: install Python 3.9+ and FFmpeg, ensure both are on PATH, run `python server.py` (Windows) or `python3 server.py` (Linux).

## Workflow
Import audio, choose a preset, generate a 30-second level-matched preview, switch A/B, adjust controls, export the full track, and download audio and the JSON measurement report. Preview metrics are measured before matching gain. Long recordings are streamed to disk rather than loaded into browser memory. Keep free disk space for source, previews and exports. File limit 8 GiB; mono/stereo only. WAV and FLAC preserve source sample rate; lossy exports cap it at 48 kHz.

The engine uses real FFmpeg digital signal processing: optional high-pass filter, impulse restoration, adaptive spectral denoising, upper-mid/high EQ, low-mid warmth, light compression and stereo width adjustment. It measures EBU R128 loudness, calculates static gain with headroom, renders and measures the decoded export. It retries if the true-peak ceiling is exceeded, and flags any failure. It does not use heavy compression to force the target.

## Limitations
Restoration, not source separation or generative AI. Cannot reliably reconstruct incorrect notes, timing, mechanical phrasing, separated instruments, or fix all existing distortion. Noise reduction may remove intentional ambience. Test different sections by ear. Very short/silent audio may not have measurable loudness. Long tracks require CPU time and disk space. Normal shutdown deletes temporary files; abnormal termination may leave files in the OS temporary directory (prefix `auraluna-humanizer-`). Localhost only: do not expose this development server publicly.

## Architecture
index.html owns UI state and playback; server.py validates inputs, runs FFmpeg, manages jobs, verifies exports and streams files. Disk-based processing was chosen over whole-file browser decoding for long tracks.


## Online browser edition (GitHub Pages)
Publish `main` / `/docs` from Settings → Pages → Deploy from a branch. The static website performs audio decoding and restoration in the browser, not on a GitHub server. V1.2 supports mono/stereo PCM WAV up to two hours (standard RIFF size and browser storage constraints apply), streaming two-pass processing, 24-bit PCM WAV with TPDF dither, RMS/sample peak measurements and A/B playback. Compressed inputs up to 250 MB are decoded in memory and may fail for long tracks; use PCM WAV for one-hour music. Large output is written to browser origin-private disk storage. Download before closing the page. The local Python/FFmpeg edition remains separate for longer tracks, LUFS/true-peak measurement and other export formats. Browser edition has not yet been end-to-end tested. No paid APIs or external uploads.


### Long-form verification
Synthetic stereo DSP core test: 5,000 frames, whole vs 137-frame chunks, maximum difference 0. 24-bit dithered quantization maximum absolute error 1.64e-7. One-hour 48 kHz stereo WAV payload header: 1,036,800,000 bytes. These are algorithm tests, not an hour-long browser stress test or proof of subjective professional sound. The browser edition measures sample peak and RMS, not true peak or LUFS. For a studio-quality assessment, compare against the original and a reference track at equal loudness.


### Browser V1.3 — volume and balance
Output gain −30 to +6 dB, optional RMS normalization before gain, manual stereo balance, optional automatic channel RMS balancing (attenuate louder side by up to 6 dB), bass/mid/treble EQ and 0–30 second continuous fades. New controls default to neutral, with normalization off so volume reduction is not undone. Existing peak protection applies. A/B matching is optional; disable it to audition the actual level change. Stereo balance measures the whole processed mix and does not isolate instruments. Synthetic tests: −6 dB gain ≈0.501187, 6 dB channel imbalance corrected within 0.03 dB, fade endpoints zero, 10-second multi-chunk encoded PCM length 480044 bytes using a memory Blob shim. Browser UI and long-file disk storage path not independently retested.


### Browser V1.5 — compressed export
After restoration, select MP3 or M4A and 128/192/256/320 kbps; 256 kbps is the default. One hour at 256 kbps is about 115.2 MB versus 1036.8 MB for stereo 48 kHz 24-bit WAV. Uses the existing disk-backed WAV master, not a second restoration. MP3 uses unmodified LAME JavaScript (see docs/vendor/NOTICE.txt); M4A requires native WebCodecs AAC support. Supported compressed-master sample rates: 32, 44.1, 48 kHz. Applies 1 dB extra gain headroom before lossy encoding; this is not true-peak verification. Browser checks opening and approximate duration before download; no claim of full decoded integrity or true-peak compliance. For that use the local FFmpeg edition. Synthetic short MP3 tests passed all four bitrates in an isolated runtime; M4A container tested structurally. Independent FFmpeg regression at tests/compressed-smoke.cjs, live browser and hour-long compressed encoding require verification.

## V2.1 · Intelligent tone and range smoothing (local engine)
The local Python edition now offers 9 tonal presets, 7 manual frequency gains and 11 smoothing controls. The engine derives relative band energy and RMS from each one-second FFT window, uses recording-relative robust percentiles to identify candidate outliers, and writes bounded, smoothed FFmpeg EQ/gain automation commands. Automatic mode ignores manual band boosts and uses only conservative outlier cuts, with independent spectral/dynamic checks and rollback to original-spectrum mastering if the candidate fails. Manual mode includes optional mild parallel peak compression and opening attenuation; manual EQ is intentional, not subject to automatic artistic approval. Matched 30-second previews and full-length comparison are available through the existing local UI. WAV/M4A exports use existing duration and peak checks. Presets are instrument *hints*, not classifiers. Mixed-track pitch editing, verified note/phrase reconstruction, instrument-specific stems, perceptual fidelity certification and live slider DSP are not implemented. The GitHub Pages browser edition is unchanged; launch the local engine for this feature.

## V2.2 · Section 28: vibration and resonance (local edition)
Research: FFmpeg parametric EQ and asendcmd (https://ffmpeg.org/ffmpeg-filters.html); Audacity narrow-notch guidance (https://manual.audacityteam.org/man/notch_filter.html); HPSS and its limitations on attacks and vibrato (https://librosa.org/doc/latest/auto_tutorials/03-advanced/plot_hprss.html and https://link.springer.com/article/10.1186/s13636-014-0026-5). Chosen approach: bounded narrow peaking attenuation with continuous filter state rather than hard notches, broad spectral subtraction, or HPSS removal of entire components. One-second FFTs track mains-like 50/60 Hz families, persistent lines, relative energy, quieter-window coverage, and timestamps. Ten-millisecond envelopes provide periodic amplitude/stereo indicators. Confidence labels are heuristics, not probabilities. Automatic mode applies only a multi-line mains-like pattern with sufficient persistence and level variation; manual review can permit shallow ambiguous line cuts. Independent decoded WAV target-line reduction, off-target partial checks, spectral/dynamic checks and existing true-peak/duration/stereo checks reject failed candidates and fall back to tone-only or original-spectrum mastering. Modulation indicators are not pitch estimates; artificial versus natural vibrato, mixed-source identification, phase reconstruction, dereverberation, spectral subtraction, HPSS and pitch correction remain unimplemented. No guarantee of removing all AI artifacts. Test fixtures use synthetic tones; real acoustic listening and four-hour validation are still required. Static browser edition unchanged.

### Browser edition v1.6
The online editor includes manual seven-band tone controls and opt-in narrow 50/60 Hz hum attenuation (fundamental plus first two harmonics). These are not the local adaptive detection, verification and rollback engine. The browser edition retains its existing two-hour/RIFF/storage limits and browser-dependent AAC support. Professional features use port 8791. No other studio server is modified.

## Browser V2.2 adaptive edition
The public Pages editor now includes automatic full-track tonal and mains-like interference analysis, time-varying EQ and linked gain, independent decoded WAV spectral checks with rollback, selectable smoothing presets, a matched 30-second preview, and a JSON report. It uses standard browser JavaScript and local storage, not the Python service. Four-hour duration limit is conditional on RIFF size, browser storage and hardware; real long-duration testing remains outstanding. Automatic mode intentionally ignores manual EQ, tuning and mix settings; manual restore remains available. Browser AAC export requires native codec support. No instrument classifier, artificial pitch/vibrato reconstruction, dereverberation, HPSS, or true-peak/LUFS validation in the browser. Run node tests/adaptive-smoke.cjs for synthetic detection and output checks.

Browser V2.2.1: target-containing bands are checked per-window outside the exact supported hum lines; manual adaptive restore and preview use selected controls. Artificial vibrato correction remains disabled. The synthetic render test verifies decoded duration and selective hum reduction; acoustic listening, long-duration storage and native browser AAC still require verification.

## Browser V2.2.2 — compact-first rendering
Default Direct M4A/MP3 mode uses a repeatable sequential PCM renderer, not an intermediate WAV or OPFS. The same DSP state is rebuilt at frame zero for each pass, PCM sample peaks and adaptive spectral checks run before encoding, and the encoded output receives a metadata duration check. Output bytes are still held in browser memory. Native AAC support is required for M4A; choose MP3 if unsupported. WAV remains optional and requires quota for large files. Select format and bitrate before processing. Direct compressed output is not independently decoded for post-codec spectral/true-peak checks. No four-hour memory/performance guarantee.

Browser V2.2.3: completed audio is automatically loaded into the comparison player after successful encoding and metadata validation; nearby buttons generate an independent 30-second excerpt, switch to full recording, or download the already encoded output. Excerpt reports are separate from full-track reports. Full analysis is shown as completed only once the audio file is ready. No additional full-length WAV is created.

Browser V2.3: one three-step workflow (upload, choose preset/format, enhance and download). Completed output is immediately visible below the enhancement controls with one primary download button; file type and size are shown. Preview, manual controls and technical reports are collapsed until needed. Existing audio processing engines and direct compact storage path remain unchanged.
