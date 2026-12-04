#!/usr/bin/env bash
# The emulator action executes each input line in a separate shell.
# Keep the actual Gradle result and log collection in one process.
set -u
status=0
gradle -p mobile/android --no-daemon connectedDebugAndroidTest || status=$?
adb logcat -d -s SparkyGLES:I AndroidRuntime:E > native-graphics.log || true
cat native-graphics.log
exit "$status"
