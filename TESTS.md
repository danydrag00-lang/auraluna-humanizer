# Verification

A 5-second synthetic stereo tone mixed with low-level white noise (44.1 kHz) was uploaded through the HTTP API. The server returned audio metadata, generated both A/B WAV excerpts, and exported all four formats successfully. All file endpoints returned correct HTTP 206 byte ranges.

| Export | Target LUFS | Measured LUFS | Measured dBTP | Peak ceiling |
|---|---:|---:|---:|---|
| WAV | -18 | -17.96 | -17.09 | Pass |
| MP3 | -22 | -22.05 | -21.01 | Pass |
| M4A | -16 | -16.05 | -15.03 | Pass |
| FLAC | -18 | -18.05 | -16.97 | Pass |

All targets were within 0.5 LU. Both Python and JavaScript syntax checks passed. The test verifies functionality only; it does not establish perceptual improvement on real music, Mac compatibility in the user's environment, or a full one-hour stress test. Browser playback and visual layout have not been independently end-to-end tested.
