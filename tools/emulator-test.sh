#!/usr/bin/env bash
# Перевіряє на запущеному емуляторі, що застосунок не падає і тримає фонову службу. Потрібен adb і змінна PKG.
set -u
apk=$1
failed=0

state() { # назва перевірки, чи обов'язкова
  local pid dump fg kind
  pid=$(adb shell pidof "$PKG" | tr -d '\r')
  dump=$(adb shell dumpsys activity services "$PKG/org.telegram.messenger.NotificationsService" | tr -d '\r')
  fg=$(grep -oE 'isForeground=(true|false)|types=0x[0-9a-fA-F]+' <<< "$dump" | sort -u | tr '\n' ' ')
  if ! grep -q 'ServiceRecord{' <<< "$dump"; then kind="зупинена"; elif [[ "$fg" == *isForeground=true* ]]; then kind="foreground"; else kind="звичайна фонова"; fi
  echo "[$1] процес: ${pid:-немає}, стан $(adb shell cat /proc/${pid:-0}/oom_score_adj 2> /dev/null | tr -d '\r'); служба: $kind $fg"
  if [[ "$fg" != *isForeground=true* ]]; then echo "::error::$1: фонова служба не тримається"; failed=1; fi
}

echo "Android $(adb shell getprop ro.build.version.release), $(adb shell getprop ro.product.cpu.abilist)"
adb install -r "$apk" || exit 1
adb shell pm grant "$PKG" android.permission.POST_NOTIFICATIONS
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 > /dev/null 2>&1
sleep 45
echo "На екрані: $(adb shell dumpsys activity activities | grep -m1 -E 'topResumedActivity' | tr -d '\r')"
state "відкрито"

adb shell input keyevent KEYCODE_HOME
sleep 5
adb shell am make-uid-idle "$PKG" # те саме Android робить сам приблизно за хвилину після згортання
sleep 90
state "згорнуто"

adb reboot
sleep 15
timeout 400 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
sleep 75
state "після перезавантаження, без відкриття"

echo "--- падіння"
adb logcat -d -b crash | tail -40
adb logcat -d | grep -E "ForegroundService.*(NotAllowed|DidNotStart)|FATAL EXCEPTION" | tail -5
if adb logcat -d -b crash | grep -q "Process: $PKG"; then echo "::error::Застосунок упав"; failed=1; fi
exit $failed
