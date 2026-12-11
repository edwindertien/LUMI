"""LUMI eyes — command line.

  python3 lumi_eyes.py                      run (mode from config, default: debug window)
  python3 lumi_eyes.py --mode show          fullscreen, eyes top-left (for the LED box)
  python3 lumi_eyes.py --output fbdev       raw framebuffer, no SDL video (Pi Zero, lightest)
  python3 lumi_eyes.py --profile xbox       use another joystick profile
  python3 lumi_eyes.py --config stage.yaml  extra config overlay
  python3 lumi_eyes.py probe                live joystick values
  python3 lumi_eyes.py learn myrc           learn a joystick profile -> config/profiles/myrc.yaml
  python3 lumi_eyes.py profiles             list stored profiles
"""
from __future__ import annotations

import argparse


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lumi_eyes", description="LUMI robot eyes")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "probe", "learn", "profiles"])
    ap.add_argument("name", nargs="?", help="profile name for 'learn'")
    ap.add_argument("--mode", choices=["show", "debug"])
    ap.add_argument("--output", choices=["pygame", "fbdev"])
    ap.add_argument("--profile")
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--joystick", type=int, help="joystick index for probe/learn")
    a = ap.parse_args(argv)

    if a.command == "probe":
        from .tools import probe
        return probe(a.joystick)
    if a.command == "learn":
        from .tools import learn
        if not a.name:
            ap.error("learn needs a profile name, e.g.  learn picocontrol")
        return learn(a.name, a.joystick)
    if a.command == "profiles":
        from .tools import show_profiles
        return show_profiles()

    from .app import App
    from .config import load_config
    cfg = load_config(a.config)
    App(cfg, mode=a.mode, output=a.output, profile=a.profile).run()


if __name__ == "__main__":
    main()
