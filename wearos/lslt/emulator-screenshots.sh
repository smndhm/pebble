#!/usr/bin/env bash
# Install the watch face on a running Wear OS emulator, make it the current
# watch face and take screenshots: a few seconds apart, as the minute digits
# grow bolder over the minute, then in ambient mode. With a second APK, also
# take screenshots of that one: the same watch face with other default colors.
# Usage: emulator-screenshots.sh <output directory> <apk> [<colors apk>]
set -euo pipefail

out=$1
apk=$2
colors_apk=${3:-}
package=io.github.smndhm.lslt

watch_face_services() {
  adb shell dumpsys activity services | grep -iE 'ServiceRecord\{.*(watchface|wff)' || true
}

screen_state() {
  adb shell dumpsys power | grep -iE 'mWakefulness=|mStayOn=' || true
}

shot() {
  local time
  time=$(adb shell date +%H-%M-%S | tr -d '\r')
  adb exec-out screencap -p > "$out/$1-$time.png"
}

set_watch_face() {
  adb install -r "$1"
  for attempt in 1 2 3; do
    adb shell am broadcast -a com.google.android.wearable.app.DEBUG_SURFACE \
      --es operation set-watchface --es watchFaceId "$package"
    sleep 15
    echo "Watch face services after attempt $attempt:"
    watch_face_services
  done
  # The screen keeps showing the previous watch face until it is touched.
  adb shell input tap 227 227
  sleep 5
}

mkdir -p "$out"
adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do sleep 2; done
# The watch shows "Starting…" for a while after boot: a watch face set then is lost.
sleep 60
adb shell svc power stayon true
adb shell input keyevent KEYCODE_WAKEUP

set_watch_face "$apk"
for n in 1 2 3 4; do
  shot "$n"
  sleep 15
done

# Ambient mode: with always-on display, the screen dims instead of turning off.
adb shell settings put global ambient_enabled 1 || true
adb shell settings put secure doze_always_on 1 || true
adb shell svc power stayon false
adb shell input keyevent KEYCODE_SLEEP
for n in 1 2; do
  sleep 10
  echo "Screen state for ambient-$n:"
  screen_state
  shot "ambient-$n"
done
adb shell input keyevent KEYCODE_WAKEUP
adb shell svc power stayon true
sleep 5
adb shell input tap 227 227
sleep 5
shot awake

if [ -n "$colors_apk" ]; then
  # Uninstall first: a reinstall keeps the colors saved for the watch face.
  adb uninstall "$package"
  sleep 10
  set_watch_face "$colors_apk"
  shot colors-1
  sleep 20
  shot colors-2
fi

# What the watch face runtime said, to see why if the watch face is not shown.
echo "Watch face log:"
adb logcat -d | grep -iE 'watchface|wff|declarative|runtime|lslt|ambient' | grep -viE 'healthservices' | tail -150 || true
