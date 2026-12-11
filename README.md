# LUMI eyes (Python)

Python/pygame port of `eyecontrol.pde`, the Processing sketch that drives LUMI's two
96×80 LED-matrix eyes. The LED box grabs the first 192×80 pixels of the HDMI picture, so in
**show** mode the eyes are drawn 1:1 in the top-left corner and the rest of the frame is free
(optional status panel, visible only on a monitor).

```
python3 lumi_eyes.py                 # debug window: enlarged LED preview + live input panel
python3 lumi_eyes.py --mode show     # fullscreen, eyes top-left (production)
python3 lumi_eyes.py --output fbdev  # write straight into /dev/fb0 (lightest, Pi Zero v1)
python3 lumi_eyes.py probe           # live joystick values
python3 lumi_eyes.py learn myrc      # learn a joystick profile by moving the controls
python3 lumi_eyes.py profiles        # list stored profiles
```

Requirements: Python ≥ 3.9, pygame 2, PyYAML (`sudo apt install python3-pygame python3-yaml`,
or `pip install pygame pyyaml` on a laptop).

## Project layout

| path | what |
|---|---|
| `lumieyes/renderer.py` | layer-by-layer port of `drawEyes()` (images, crops, tint, lids, dimming, POV images) |
| `lumieyes/behaviour.py` | timing logic of `draw()`: smoothing, blinks, wander, pupil focus/dilation, sleep |
| `lumieyes/actions.py` | button combos → sounds / emotions / sleep-wake (`getUserInput()` if-blocks) |
| `lumieyes/inputs/` | sources: `joystick`, `keyboard`, `mouse`, `auto` (gaze), `udp`, `camera` (stub) |
| `lumieyes/display.py` | outputs: `show`, `debug`, `fbdev` |
| `config/default.yaml` | every constant and mapping (the sketch's "CHANGE THIS" values live here) |
| `config/profiles/*.yaml` | joystick mappings (replacement for GameControlPlus' `gamepad_eyes`) |
| `config/local.yaml` | *your* overrides, deep-merged on top of default (create it) |
| `deploy/` | systemd service + Pi setup script |

## How control works

All sources speak the same logical controls as the GameControlPlus config:
axes `XPOS YPOS` (gaze), `ZPOS` (brightness), `ZROTATE` (emotion dial), buttons
`EYELID DILATE A B X Y RT RS START BACK`, hat `POV`.

* **Gaze** comes from the first *active* source in `input.priority`
  (default `joystick, udp, mouse, keyboard, camera, auto`).
  Keyboard and mouse count as active for a few seconds after you touch them; `auto` is always
  active, so with no controller the eyes look around by themselves instead of the sketch's
  `System.exit()`.
* **Buttons** from all sources are combined, so you can fire a sound from the keyboard while the
  RC transmitter drives the gaze.
* `input.joystick.idle_timeout_s > 0` hands the gaze to auto mode when the sticks haven't moved
  for that long (brightness and buttons stay with the joystick). Useful when the operator puts
  the transmitter down.
* The joystick is hot-plugged: unplug the picoControl receiver and the eyes go autonomous,
  plug it back and control returns.

### Default bindings

| logical | picoControl (profile) | keyboard | mouse / trackpad | effect |
|---|---|---|---|---|
| XPOS/YPOS | axis 1 / axis 0 | arrows, `c` = centre | pointer position | gaze |
| ZPOS | axis 2 | `+` / `-` | wheel | brightness |
| EYELID | button 0 | space | left button | close lids while held |
| DILATE | button 9 | `p` | right button | dilate pupils |
| A / X / Y / B | 1 / 4 / 5 / 2 | `a` `x` `y` `b` | | yes+happy / no+sad / calculate+calculating / angry |
| RT + A/X/Y/B | 6 + … | shift + … | | startup / shutdown / breakdown / alarm |
| RS | 7 | `m` | | moving sound |
| START / BACK | 3 / 8 | Enter / Backspace | | wake / sleep (lids closed) |
| POV 1..8 | hat 0 | `1`..`8` | | show image on both eyes (NW,N,NE,E,SE,S,SW,W) |

Debug window: `Tab` forces a gaze source (cycle), `L` LED-dot preview on/off, `F12` show/debug,
`Esc` quit. Show mode: `Ctrl+Q` quit.

### Joystick profiles

`config/profiles/picocontrol.yaml` is a translation of `data/gamepad_eyes`. JInput's Linux
button names map to SDL indices 0..9 (A, B, C, X, Y, Z, Left Thumb, Right Thumb, Left Thumb 2,
Right Thumb 2). **Check the `ZROTATE` axis index with `probe`** — the original config named it
`r`, which depends on which axes the picoControl descriptor exposes.

Easiest: `python3 lumi_eyes.py learn picocontrol` and follow the prompts — it detects which
stick/button you move, the direction (sets `invert`), and turns RC switches that appear as axes
into buttons (`{axis: 4, above: 0.5}`). Profiles are plain YAML; keep as many as you like and
select with `--profile` or `input.joystick.profile`.

### UDP (vehicle status, show control, future camera)

Enable `input.udp` and send JSON datagrams (details in `lumieyes/inputs/udp.py`):

```
echo '{"status": {"battery": "48.1 V"}}' | nc -u -w0 lumi.local 9001   # status panel
echo '{"press": "A"}'                     | nc -u -w0 lumi.local 9001   # say yes
echo '{"gaze": [0.5, -0.2]}'              | nc -u -w0 lumi.local 9001   # look there
```

A camera tracker is best run as its own process sending `gaze` messages — the eye loop stays
light and can't be frozen by the vision code. `inputs/camera.py` is the in-process placeholder.

## Differences from the sketch (on purpose)

1. **Expressions now show.** In the sketch every `emotionalState = …` assignment is commented
   out, so the happy/sad/calculating/angry lids, the eye raise/lower and the rotating
   "calculating" dots were never drawn — only the colour tints. Here the emotion follows the
   action's sound. `eyes.expressive_lids: false` restores the tint-only look of the current show.
2. If two emotional sounds overlap, the most recent one wins (sketch: fixed tint priority).
3. Images are loaded once (the sketch re-read ~40 PNGs from disk every frame).
4. Pupils start at base size instead of 0.
5. No controller → autonomous gaze instead of exiting.
6. Behaviour runs at a fixed 60 Hz even if rendering is slower, so blink/lid timing matches
   the sketch on a slow Pi.
7. `ZROTATE` can optionally pick the emotion (`emotions.axis_enabled`) — the sketch computed
   this but never used it.

## Raspberry Pi Zero notes

* **Pi Zero 2 W recommended** (same footprint, 4 cores). The Zero / Zero W (ARMv6, 1 core)
  works; if it can't keep 60 fps, set `eyes.lid_antialias: 1`, `display.fps: 30`, or use
  `--output fbdev`. Behaviour timing is unaffected either way.
* No desktop needed: Pi OS **Lite** + `SDL_VIDEODRIVER=kmsdrm` (set by the service).
* Set the HDMI mode to what the LED box expects (`video=HDMI-A-1:WxH@60D` in `cmdline.txt`);
  keep it low (e.g. 640×480 / 1024×768) — less to push per frame. No VGA converter needed.
* Audio needs a USB sound card or an I2S DAC/amp; without one the app runs silent and emotions
  last `sounds.fallback_duration_s`.
* Run `bash deploy/setup-pi.sh`, then enable the overlay (read-only) filesystem for a vehicle.
