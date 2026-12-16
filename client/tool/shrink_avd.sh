#!/usr/bin/env bash
# The API 34 image asks for a userdata partition larger than the free disk.
set -eu
cfg="${HOME}/.android/avd/test.avd/config.ini"
if [ -f "$cfg" ]; then
  sed -i '/^disk.dataPartition.size/d' "$cfg"
  sed -i '/^sdcard.size/d' "$cfg"
  printf 'disk.dataPartition.size=1536M\nsdcard.size=64M\nhw.sdCard=no\n' >> "$cfg"
fi
rm -f "${HOME}/.android/avd/test.avd"/userdata*.img
df -h "${HOME}" || true
