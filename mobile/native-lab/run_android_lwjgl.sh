#!/usr/bin/env bash
set -euo pipefail
remote=/data/local/tmp/sparky-lwjgl-probe
trap 'adb shell rm -rf /data/local/tmp/sparky-lwjgl-probe >/dev/null 2>&1 || true' EXIT
adb shell mkdir -p "$remote/jre"
adb push candidate-work/emulator-staged/. "$remote/jre/"
adb shell chmod 755 "$remote/jre/bin/java"
adb push candidate-work/SparkyLwjglProbe.class "$remote/"
for version in 3.3.3 3.4.1; do
    adb shell mkdir -p "$remote/lwjgl-$version"
    adb push "candidate-work/lwjgl-$version/." "$remote/lwjgl-$version/"
done
failed=0
for version in 3.3.3 3.4.1; do
    log="candidate-audit/android-lwjgl-$version.log"
    status=0
    timeout 90 adb shell "export JAVA_HOME=$remote/jre; export LD_LIBRARY_PATH=$remote/jre/lib:$remote/jre/lib/server:$remote/jre/lib/jli:$remote/lwjgl-$version/native; $remote/jre/bin/java -Xmx128m -Dorg.lwjgl.librarypath=$remote/lwjgl-$version/native -cp $remote:$remote/lwjgl-$version/lwjgl.jar SparkyLwjglProbe $version" > "$log" 2>&1 || status=$?
    cat "$log"
    if [ "$status" -ne 0 ] || ! grep -F "SPARKY_ANDROID_LWJGL_OK $version" "$log"; then
        failed=1
    fi
done
exit "$failed"
