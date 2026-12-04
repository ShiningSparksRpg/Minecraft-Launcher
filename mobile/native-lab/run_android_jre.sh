#!/usr/bin/env bash
set -euo pipefail
jre="candidate-work/emulator-staged"
remote=/data/local/tmp/sparky-jre-probe
trap 'adb shell rm -rf /data/local/tmp/sparky-jre-probe >/dev/null 2>&1 || true' EXIT
if [ ! -f "$jre/bin/java" ]; then
    echo "Candidate has no standalone bin/java; embedded JLI bootstrap required" | tee candidate-audit/android-java-version.log
    exit 1
fi
adb shell mkdir -p "$remote"
adb push "$jre/." "$remote/"
adb push candidate-work/SparkyAndroidProbe.class "$remote/"
adb shell chmod 755 "$remote/bin/java"
adb shell getconf PAGE_SIZE | tee candidate-audit/emulator-page-size.log
status=0
timeout 60 adb shell 'export JAVA_HOME=/data/local/tmp/sparky-jre-probe; export LD_LIBRARY_PATH=$JAVA_HOME/lib:$JAVA_HOME/lib/server:$JAVA_HOME/lib/jli; "$JAVA_HOME/bin/java" -version' > candidate-audit/android-java-version.log 2>&1 || status=$?
cat candidate-audit/android-java-version.log
test "$status" -eq 0
grep -E 'version "21([.+-]|")' candidate-audit/android-java-version.log
status=0
timeout 60 adb shell 'export JAVA_HOME=/data/local/tmp/sparky-jre-probe; export LD_LIBRARY_PATH=$JAVA_HOME/lib:$JAVA_HOME/lib/server:$JAVA_HOME/lib/jli; "$JAVA_HOME/bin/java" -Xmx128m -cp "$JAVA_HOME" SparkyAndroidProbe' > candidate-audit/android-java-execution.log 2>&1 || status=$?
cat candidate-audit/android-java-execution.log
test "$status" -eq 0
grep -F SPARKY_ANDROID_JAVA21_OK candidate-audit/android-java-execution.log
