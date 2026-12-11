#!/bin/bash
# Set up LUMI eyes on Raspberry Pi OS Lite (Bookworm), Pi Zero / Zero W / Zero 2 W.
# Run from the project folder:  bash deploy/setup-pi.sh
set -e
cd "$(dirname "$0")/.."
DIR="$(pwd)"
USER_NAME="${SUDO_USER:-$USER}"

echo "== packages"
sudo apt-get update
sudo apt-get install -y python3-pygame python3-yaml python3-evdev

echo "== permissions (display, input devices, audio)"
sudo usermod -aG video,render,input,audio "$USER_NAME"

echo "== service"
sed -e "s|/home/pi/lumi-eyes|$DIR|g" -e "s|^User=pi|User=$USER_NAME|" \
    deploy/lumi-eyes.service | sudo tee /etc/systemd/system/lumi-eyes.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable lumi-eyes.service

cat <<'EOT'

== Done. Remaining manual steps:

1. HDMI mode for the LED box (use the resolution the laptop sent through the VGA converter).
   Add to the END of the single line in /boot/firmware/cmdline.txt, e.g. for 1024x768@60:
       video=HDMI-A-1:1024x768@60D
   ("D" forces the output on even if the LED box reports no EDID / hotplug.)

2. Audio: the Pi Zero has no headphone jack. Use a USB sound card or an I2S DAC/amp
   (e.g. MAX98357A: add  dtoverlay=max98357a  to /boot/firmware/config.txt).

3. Robustness on a vehicle: after testing, enable the read-only overlay filesystem
   (sudo raspi-config -> Performance -> Overlay File System) so power cuts can't corrupt the SD card.
   Put site-specific settings in config/local.yaml BEFORE you do that.

4. Reboot:  sudo reboot      Logs:  journalctl -u lumi-eyes -f
EOT
