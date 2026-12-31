#!/usr/bin/env bash
# Use only a disposable emulator and synthetic shift times. Never distribute this probe.
set -eu
cd "$(dirname "$0")/../../mobile"
serial="${1:?Pass the serial of a disposable Android API 36 emulator}"
[[ "$serial" =~ ^emulator-[0-9]+$ ]] || exit 1
device() { adb -s "$serial" "$@"; }
[[ "$(device shell getprop ro.kernel.qemu | tr -d '\r')" = 1 ]] || exit 1
pkg=com.smartattendance.employee.alarmprobe
work=$(mktemp -d)
python3 scripts/clean_source.py "$work/mobile"
cd "$work/mobile"
python3 - <<'PY'
from pathlib import Path
p = Path('android/app/build.gradle.kts')
p.write_text(p.read_text().replace('-> ".staging"', '-> ".alarmprobe"'))
assert '-> ".alarmprobe"' in p.read_text()
PY
cat >android/app/src/main/kotlin/com/smartattendance/employee/MainActivity.kt <<'KT'
package com.smartattendance.employee

class MainActivity : io.flutter.embedding.android.FlutterFragmentActivity() {
    override fun getInitialRoute(): String = intent.getIntExtra("offset", 0).toString()
}
KT
cat >lib/main.dart <<'DART'
import 'package:flutter/widgets.dart';
import 'package:flutter/services.dart';
import 'features/attendance/data/checkout_reminders.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final offset=int.parse(WidgetsBinding.instance.platformDispatcher.defaultRouteName);
  final service=CheckoutReminders()..bind('synthetic','example');
  await CheckoutReminders.channel.invokeMethod<String>('status');
  if(offset==0){
    await service.background('synthetic','example',()async=>null);
  } else {
    await service.update(DateTime.now().subtract(Duration(minutes:offset)).add(const Duration(seconds:18)));
  }
  await SystemNavigator.pop();
}
DART
flutter pub get --offline --enforce-lockfile
flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=DEVICE_REPLACEMENT_ENABLED=true
device install -r -g build/app/outputs/flutter-apk/app-debug.apk
device shell appops set "$pkg" SCHEDULE_EXACT_ALARM allow
launch() {
  device shell am start -W -n "$pkg/com.smartattendance.employee.MainActivity" --ei offset "$1" >/dev/null
  sleep 5
}
notification() {
  device shell dumpsys notification | grep "NotificationRecord(.*pkg=$pkg .*id=5011 " | wc -l | tr -d ' '
}
for offset in -15 15 60; do
  launch "$offset"
  device shell am kill "$pkg"
  sleep 2
  test -z "$(device shell pidof "$pkg")"
  sleep 17
  test "$(notification)" -eq 1
  case "$offset" in -15) mask=1;; 15) mask=2;; 60) mask=4;; esac
  device shell run-as "$pkg" cat shared_prefs/checkout_reminders.xml | grep "name=\"sent\" value=\"$mask\""
  launch 0
  test "$(notification)" -eq 0
  echo "Verified $offset and cancellation"
done
launch -15
test "$(device shell dumpsys alarm | grep -c 'RTC_WAKEUP.*alarmprobe')" -eq 3
launch 0
test "$(device shell dumpsys alarm | grep -c 'RTC_WAKEUP.*alarmprobe')" -eq 0
device shell am kill "$pkg"
sleep 14
test "$(notification)" -eq 0
echo "Verified cancellation before delivery"
