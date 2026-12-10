# Draft — review evidence before posting

Suggested destination: https://github.com/alsa-project/alsa-ucm-conf/issues (and Linux kernel `sof_es8336.c` / `es8326.c` if a DMI quirk + bias-level fix are appropriate)

Suggested title: Positivo C4128A-14 (N14DP9R) / ES8326: inverted jack-detect quirk (`0x40`), bias-level standby mute on route switch, and UCM mismatch

## Hardware and software verified locally

- DMI system vendor: Positivo Tecnologia SA
- DMI product: C4128A-14
- DMI board: N14DP9R
- ACPI/I2C device: ESSX8326:00
- Bound codec driver: es8326 (`snd_soc_sof_es8336` + `snd_soc_es8326`)
- SOF topology: `intel/sof-tplg/sof-glk-es8336-ssp0.tplg`
- Distribution: Arch Linux
- Kernel package: `7.3.6.arch1-2` (originally diagnosed on `7.2.7` / `7.2.8`)
- `alsa-ucm-conf`: `1.2.16.1-1`
- `alsa-lib`: `1.2.16.1-1`
- PipeWire: `1.6.12-1`
- WirePlumber: `0.5.19-1`
- SOF firmware package: `2026.09.2-1`

No serial numbers, usernames, account identifiers or credentials are included here.

## Problem and scope

I am a Positivo C4128A-14 user running Arch Linux. With the local configuration and kernel module quirk described here, **both internal speakers and automatic 3.5 mm headphone jack switching (muting speakers when headphones are plugged in) are working normally**, confirmed physically on this notebook. The microphone and HDMI audio remain untested.

The installed `Intel/sof-essx8336` UCM `BootSequence` references `Left/Right Headphone Mixer DAC` switches, `Headphone Playback Volume` and `Headphone Mixer Volume`. On this board, `es8326` instead exposes `DAC Playback Volume`, `HPL/HPR Playback Volume`, `SPKL/SPKR Playback Volume`, `HPL/HPR Volume`, `HPVol SPKVol Switch`, `Speaker Switch`, `Headphone Switch`, `Internal Mic Switch`, `Headset Mic Switch`, `Headphone Jack` and `Headset Mic Jack`, causing `spa.alsa: Failed to get the verb HiFi` / `No UCM verb is valid`.

## Kernel findings validated physically on this board

1. **Inverted jack-detect polarity (`SOF_ES8336_JD_INVERTED`, `quirk=0x40`):**
   - Without a board quirk, `sof-essx8336` loads with `quirk mask 0x0` (`SSP0`).
   - `Headphone Jack` reports `1` when unplugged and `0` when plugged in. When headphones are plugged in with `quirk=0x0`, `es8326_jack_detect_handler` runs its removal/retry path and forces `Headphone Switch = 0`.
   - Loading `snd_soc_sof_es8336` with `quirk=0x40` (`Overriding quirk 0x0 => 0x40`, `quirk JD inverted enabled`, passing `everest,jack-detect-inverted` to `es8326`) fixes `Headphone Jack` polarity (`0` unplugged, `1` plugged) and `Headphone Switch` behavior.
   - Note: DMI `PositivoTecnologiaSA` / `C4128A-14` / `N14DP9R` appears to need `SOF_ES8336_JD_INVERTED` (`BIT(6)` = `0x40`) in `sof_es8336_quirk_table`.

2. **ES8326 codec stuck muted after route switching while PCM0 is running:**
   - Observed via `/sys/kernel/debug/regmap/i2c-ESSX8326:00/registers` during active playback (`PCM0` `RUNNING`, DAPM `bias_level` = `On`): after plugging/unplugging headphones, registers `0x02` and `0x07` were left at `02: c0` and `07: ed` (power-down bits set), causing complete silence on both headphones and speakers until `PCM0` was closed and reopened.
   - Inspecting `snd-soc-es8326.ko`: `es8326_set_bias_level(SND_SOC_BIAS_STANDBY)` sets `reg 0x02 |= 0xc0` and `reg 0x07 |= 0x80`, whereas `es8326_set_bias_level(SND_SOC_BIAS_ON)` does not clear them; those bits are only cleared by `es8326_mute(0)` when a PCM stream starts from closed state.
   - Suspending and immediately resuming the PipeWire sink (`pactl suspend-sink <sink> 1` -> `0.15s` -> `0`) closes and reopens `PCM0`, immediately restoring `02: 00` and `07: 6d` and restoring audio output.

## Additional symptom reported by the notebook owner

In earlier tests with **Zorin OS and Linux Mint**, audio worked for approximately 10–15 minutes and then went silent until reboot. The distribution versions and kernels used in those tests were not recorded.

## Local workaround, as implemented

- Set `options snd_soc_sof_es8336 quirk=0x40` in `/etc/modprobe.d/vision14-es8326.conf`.
- Match the onboard `sof-essx8336` PipeWire device, disable UCM, and load a custom ACP profile exposing both `vision14-speaker` and `vision14-headphones` ports controlled by `[Jack Headphone]`.
- Initialize `Speaker Switch` / `Headphone Switch` according to `Headphone Jack` and set available digital `DAC/HPL/HPR/SPKL/SPKR` playback controls to `<= 0 dB` via `libasound` TLV before WirePlumber starts.
- Run a lightweight user service (`vision14_jack_reopen.py`) watching `pactl subscribe` to reopen `PCM0` via `pactl suspend-sink` whenever the active port changes.

## Python and native C implementations

This repository provides the Python implementation (including `vision14_jack_reopen.py`) and a native C port of mixer initialization, activation and manifest-based undo (`src/audio_interno.c`, `src/audio_mixer.c`, `src/audio_alsa.c`). The C implementation has been tested offline with mocked ALSA/helper suites and Python/C parity tests; the live validated setup on the notebook runs the Python scripts + modprobe quirk + systemd user service.

## Evidence checklist before upstream submission

- [x] Internal speakers and automatic 3.5 mm headphone switching (muting speakers) verified physically on Positivo C4128A-14.
- [x] Verified `quirk=0x40` (`SOF_ES8336_JD_INVERTED`) resolves inverted jack polarity on `N14DP9R`.
- [x] Captured regmap evidence (`02: c0`, `07: ed` -> `02: 00`, `07: 6d` on PCM reopen) for silence after live jack switching.
- [ ] Attach a sanitized `alsa-info` report and complete ALSA control/TLV dump.
- [ ] Record the exact `ucm2` parse/enable error in an isolated test.
- [ ] Test internal/headset microphone recording and HDMI audio.
- [ ] Confirm whether existing `alsa-ucm-conf` / kernel issues cover this board.

## Maintainer questions

1. Should `PositivoTecnologiaSA` / `C4128A-14` (`N14DP9R`) be added to `sof_es8336_quirk_table` with `SOF_ES8336_JD_INVERTED`?
2. Should `es8326_set_bias_level(SND_SOC_BIAS_ON)` (or `es8326_jack_detect_handler`) avoid leaving `0x02` (`0xc0`) and `0x07` (`0x80`) set when DAPM transitions through `STANDBY` back to `ON` during active playback?
3. How should `Intel/sof-essx8336` UCM differentiate `es8326` mixer controls from `es8316` controls?

## Related primary sources

- Kernel codec driver: https://github.com/torvalds/linux/blob/master/sound/soc/codecs/es8326.c
- Kernel machine driver: https://github.com/torvalds/linux/blob/master/sound/soc/intel/boards/sof_es8336.c
- UCM BootSequence: https://github.com/alsa-project/alsa-ucm-conf/blob/master/ucm2/Intel/sof-essx8336/sof-essx8336.conf
- UCM HiFi profile: https://github.com/alsa-project/alsa-ucm-conf/blob/master/ucm2/Intel/sof-essx8336/HiFi.conf
- Related issue to compare, not assumed identical: https://github.com/alsa-project/alsa-ucm-conf/issues/407
- Kernel submission process: https://www.kernel.org/doc/html/latest/process/submitting-patches.html
