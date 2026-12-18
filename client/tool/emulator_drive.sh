#!/usr/bin/env bash
# Runs on the GitHub-hosted emulator after it has booted.
set -u

OUT="${GITHUB_WORKSPACE:-/tmp}/emulator-artifacts"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/drive.log") 2>&1

cleanup() {
  adb shell pkill -INT screenrecord >/dev/null 2>&1 || true
  sleep 3
  adb shell ls /sdcard/jerry-emulator-*.mp4 2>/dev/null | tr -d '\r' | while read -r remote; do
    [ -n "$remote" ] || continue
    adb pull "$remote" "$OUT/$(basename "$remote")" || true
  done
  local first
  first=$(ls "$OUT"/jerry-emulator-*.mp4 2>/dev/null | head -1 || true)
  if command -v ffmpeg >/dev/null 2>&1 && [ -n "$first" ]; then
    ffmpeg -y -i "$first" -vf fps=1/5 "$OUT/shot-%02d.png" || true
  fi
}
trap cleanup EXIT

if [ -n "${ANDROID_HOME:-}" ]; then
  export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
  flutter config --android-sdk "$ANDROID_HOME"
fi
adb start-server
adb devices -l

cd "$(dirname "$0")/.."

SERVICE="app.jerry.jerry/app.jerry.jerry.ScreenControlService"
enable_service() {
  adb shell settings put secure enabled_accessibility_services "$SERVICE" || true
  adb shell settings put secure accessibility_enabled 1 || true
}

echo "packages before install:"
adb shell pm list packages | grep -E 'chrome|deskclock|settings' || true

echo "local file search and live voice"
flutter test integration_test/assistant_local_test.dart -d emulator --reporter expanded
LOCAL=$?
echo "flutter local test exit $LOCAL"
if [ "$LOCAL" -ne 0 ]; then
  exit "$LOCAL"
fi

# flutter test reinstalls the app, which drops the accessibility binding.
# Keep putting the service back until the test process exits.
flutter test integration_test/real_apps_test.dart -d emulator --reporter expanded &
TEST_PID=$!
(
  i=1
  while kill -0 "$TEST_PID" 2>/dev/null; do
    adb shell screenrecord --time-limit 120 "/sdcard/jerry-emulator-$i.mp4" || true
    i=$((i + 1))
  done
) &

while kill -0 "$TEST_PID" 2>/dev/null; do
  enable_service
  sleep 2
done

wait "$TEST_PID"
STATUS=$?
echo "flutter test exit $STATUS"
exit "$STATUS"
