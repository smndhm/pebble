#!/usr/bin/env bash
# Install the watch face on a running Wear OS emulator, make it the current
# watch face and take screenshots a few seconds apart, as the minute digits
# grow bolder over the minute.
# Usage: emulator-screenshots.sh <apk> <output directory>
set -euo pipefail

apk=$1
out=$2
package=io.github.smndhm.lslt

watch_face_services() {
  adb shell dumpsys activity services | grep -iE 'ServiceRecord\{.*(watchface|wff)' || true
}

mkdir -p "$out"
adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do sleep 2; done
# The watch shows "Starting…" for a while after boot: a watch face set then is lost.
sleep 60
adb shell svc power stayon true
adb shell input keyevent KEYCODE_WAKEUP

echo "Watch face services before:"
watch_face_services

adb install -r "$apk"
for attempt in 1 2 3; do
  adb shell am broadcast -a com.google.android.wearable.app.DEBUG_SURFACE \
    --es operation set-watchface --es watchFaceId "$package"
  sleep 15
  adb exec-out screencap -p > "$out/attempt-$attempt.png"
  echo "Watch face services after attempt $attempt:"
  watch_face_services
done

# Wake the screen with a tap, as a hand would.
adb shell input tap 227 227
sleep 5

out_abs=$(cd "$out" && pwd)
for shot in 1 2 3 4; do
  time=$(adb shell date +%H-%M-%S | tr -d '\r')
  adb exec-out screencap -p > "$out/$shot-$time.png"
  # The emulator's own capture of what the display shows.
  adb emu screenrecord screenshot "$out_abs/$shot-$time-display.png" || true
  sleep 15
done

# What the watch face runtime said, to see why if the watch face is not shown.
echo "Watch face log:"
adb logcat -d | grep -iE 'watchface|wff|declarative|runtime|lslt' | grep -viE 'healthservices' | tail -150 || true
