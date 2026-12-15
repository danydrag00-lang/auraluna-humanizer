# Auraluna Humanizer v1.0

Local audio restoration website. No paid APIs, cloud uploads, accounts, or JavaScript dependencies.

## Start on macOS
1. Install Python 3.9+ and FFmpeg (including ffprobe). If using Homebrew: `brew install python ffmpeg`.
2. Unzip the project. In Terminal type `cd ` (with a space), drag the extracted `auraluna-humanizer` folder into Terminal, and press Return.
3. Run `python3 server.py`. The browser opens at http://127.0.0.1:8765. Keep Terminal open while using the studio.
4. Stop with Ctrl+C. If the port is busy, run `python3 server.py --port 8766`.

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
