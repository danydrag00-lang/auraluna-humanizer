# V2.0 professional foundation — verification evidence

## Short controlled fixture (8 seconds, 48 kHz stereo)
Executed local engine with known 8 Hz contamination. Measured sub-20 Hz spectral fraction 0.15853658554225392 → 0.0071407751155515885. Original / WAV / AAC integrated loudness −19.25 / −19.25 / −19.25 LUFS; true peaks −14.23 / −16.23 / −14.79 dBTP. WAV and M4A passed technical validation, duration 8 seconds. GitHub professional.py blob 93da068f19b598aaf8a8f07f8aa7c9a78175b777 matches tested module exactly.

Authenticated HTTP integration test passed with server.py blob b67ce910433fec3f239d56d80faf94d60fc959fc: anonymous requests denied, cross-origin POST rejected, upload, automatic job, both verified file endpoints, and HTTP Range responses passed. Browser UI was not end-to-end tested.

GitHub Actions short smoke test passed: https://github.com/danydrag00-lang/auraluna-humanizer/actions/runs/49581236879

## One-hour synthetic stereo benchmark
Generated a 3600-second 48 kHz source with tonal partials and controlled amplitude variation. The actual automatic engine completed source analysis, canonical WAV rendering and full WAV decoding. It preserved the clean source spectrum. Independently ran FFmpeg EBU R128 true-peak measurement over the entire WAV and separately encoded AAC from that exact master using the production codec settings (48 kHz, AAC, requested 256 kbps), then decoded and measured the entire M4A with EBU R128. Both completed without decoding errors.

| File | Duration (ffprobe) | Sample rate | Channels | Integrated loudness | True peak | LRA | Bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WAV 24-bit PCM | 3600.000 s | 48000 | 2 | -21.6 LUFS | -17.1 dBTP | 2.9 LU | 1036800138 |
| AAC M4A | 3600.000 s | 48000 | 2 | -21.6 LUFS | -16.7 dBTP | 2.9 LU | 114944503 |

The original automatic one-hour job was stopped during its redundant AAC encode; the full uninterrupted dual-export automatic workflow is therefore not certified for one hour. The separate one-hour WAV/M4A encoding and whole-file decoding/peak checks passed. Four-hour performance, browser interaction, acoustic naturalness, instrument-specific restoration and listening-panel assessment remain unverified. No professional artistic quality scores were assigned. Run python test_professional.py --hour to reproduce the full automated benchmark on the target machine.

## Earlier edition results

# Verification

A 5-second synthetic stereo tone mixed with low-level white noise (44.1 kHz) was uploaded through the HTTP API. The server returned audio metadata, generated both A/B WAV excerpts, and exported all four formats successfully. All file endpoints returned correct HTTP 206 byte ranges.

| Export | Target LUFS | Measured LUFS | Measured dBTP | Peak ceiling |
|---|---:|---:|---:|---|
| WAV | -18 | -17.96 | -17.09 | Pass |
| MP3 | -22 | -22.05 | -21.01 | Pass |
| M4A | -16 | -16.05 | -15.03 | Pass |
| FLAC | -18 | -18.05 | -16.97 | Pass |

All targets were within 0.5 LU. Both Python and JavaScript syntax checks passed. The test verifies functionality only; it does not establish perceptual improvement on real music, Mac compatibility in the user's environment, or a full one-hour stress test. Browser playback and visual layout have not been independently end-to-end tested.
