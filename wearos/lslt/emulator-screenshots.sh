#!/usr/bin/env bash
# Install the watch face on a running Wear OS emulator, make it the current
# watch face and take screenshots a few seconds apart, as the minute digits
# grow bolder over the minute.
# Usage: emulator-screenshots.sh <apk> <output directory>
set -euo pipefail

apk=$1
out=$2
package=io.github.smndhm.lslt

mkdir -p "$out"
adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do sleep 2; done

adb install -r "$apk"
adb shell am broadcast -a com.google.android.wearable.app.DEBUG_SURFACE \
  --es operation set-watchface --es watchFaceId "$package"
# Keep the screen on, out of ambient mode, while plugged in.
adb shell svc power stayon true
adb shell input keyevent KEYCODE_WAKEUP
sleep 10

for shot in 1 2 3 4; do
  time=$(adb shell date +%H-%M-%S | tr -d '\r')
  adb exec-out screencap -p > "$out/$shot-$time.png"
  sleep 15
done

# The watch face list, to check it was installed if the screenshots show another one.
adb shell dumpsys activity service WatchFaceService > "$out/watchface-service.txt" 2>&1 || true
