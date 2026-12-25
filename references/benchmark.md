# Twelve Seconds of Rain · Local comparison

One 60-second project, 18 shots, 1,800 frames. Same picture edit, voice, audio events, plates and English subtitles. Both runs started with **empty render caches**. Both read the same project with the same Python environment on this Intel Core i5-8365U laptop. The v2 baseline came from the v2.0.0 Git archive. The original project and exports stayed intact.

| Step | v2 | v3 | Wall time change | Ratio |
| --- | ---: | ---: | ---: | ---: |
| Picture only | 328.68 s | 328.36 s | -0.1% | 1.00× |
| Render including sound | 338.66 s | 344.13 s | +1.6% | 0.98× |
| Full verification | 75.43 s | 10.27 s | -86.4% | 7.34× |
| Verified master | 414.09 s | 354.40 s | -14.4% | 1.17× |
| Viewing copy | 188.97 s | 21.65 s | -88.5% | 8.73× |
| Including viewing copy | 603.06 s | 376.05 s | -37.6% | 1.60× |
| Unchanged render | 27.45 s | 18.53 s | -32.5% | 1.48× |

Picture is a subset of render. The verified master adds render and verification. The optional 960 × 540 viewing copy is measured separately. The last row is a second render with the completed cache, including stems and no changes. It excludes a fresh verification. All totals sum the measured stages and exclude idle time between commands.

## Picture and sound

Both renders produced the original master byte for byte, including the H.264 picture, AAC audio and embedded captions. The separate pictures, SRTs, uncompressed mix samples and four stems also matched each other. The float WAV containers differ only in the PEAK header timestamp. Frame rate was 30 fps at 1920 × 1080. Both had 48 kHz stereo audio, −16.1 LUFS integrated, −2.8 dB true peak and zero reported A/V drift. The master SHA-256 is below.

```
0f4bfa0ab0f9bfe21835a8962762d6266e46b419fc9a7627a816ce196f444a27
```

Both masters use x264 superfast CRF 17. Intel VAAPI checks the decoded frame count and timestamps on v3. The old verification decodes on the CPU. Both run audio and mono checks. The optional watch files use different lossy encoders, x264 CRF 20 and h264_vaapi QP 17. These copies are for review. Intel produced 73.1 MB, compared with 17.1 MB on the CPU. Pass `watch --compact` for a smaller CPU copy. The CPU proxy had 81 cooling holds versus six on Intel. The byte match applies to the master deliverables.

![Twelve frames from the v3 review copy](rain.jpg)

## Conditions and limits

The builds ran sequentially under the same systemd quota of 72% of one logical CPU with a 20 ms period and nice 12. The benchmark sampled the package roughly every 0.65 s between holds. At 98°C it suspended its own child process group for up to 12 s or until below 89°C. Wall times include these holds. This benchmark used a higher pause threshold than the studio worker's 94°C default.

The laptop was in use and hit 100°C on both cold runs. v2 started at 76°C, v3 at 92°C. v2 recorded 38 render cooling pauses, v3 recorded 68. Cold render CPU time fell from 228.75 to 218.86 seconds, but the picture wall time was nearly unchanged and the entire render took slightly longer. The clearest gain was GPU verification. These are individual observations with different thermal histories. Repeated times will vary. See [raw results](benchmark.json) for per-stage temperatures, CPU times and checksums.

Writing, fact-checking, art generation, recording, creative review, installation, gallery builds and archiving are outside these timings. Multiplying one minute by 10–12 gives a rough machine budget only for a film of similar complexity. Assembly, changes, extra verification and throttling can add time. A long planning test does not measure a long render.

## Repeat locally

Extract the separate Rain source package. Set PROJECT to its cut folder containing film.py. Use separate trusted checkouts or unpack the baseline from the bundle. Always choose unused output folders.

```sh
git clone --branch v2.0.0 ../Red-Thread-v3.bundle ../baseline
uv sync --frozen
systemd-run --user --wait --pipe --collect --working-directory="$PWD" -p CPUQuota=72% -p CPUQuotaPeriodSec=20ms -p Nice=12 "$PWD/.venv/bin/python" scripts/benchmark.py "$PROJECT" --base ../baseline --out ../measurement
```

The portable harness defaults to the regular 94°C threshold and alternates versions by stage. The recorded run used v2 render and verify first, then v3 render and verify, v2 and v3 viewing copies, then v3 and v2 warm builds. Conditions need to be logged again for each comparison. On machines without systemd use the Python command directly. It will have no CPU quota.


## Workflow checks

An additional rehearsal used the real 60-second aligned voice stem and Rain captions to build a new timing board. The benchmark used the original authored cut so both versions had the same work. A separate text planning test created 11 chapters and 19,800 frames of edit decisions. A two-second integration test assembled two verified Full HD chapters with a continuous reference signal. It checked exact subtitle recovery, output timing and the voice samples on both sides of the join. A three-shot edit test rebuilt one shot and reused the other two.
