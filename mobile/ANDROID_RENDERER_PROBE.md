# Android renderer probe
The JNI bridge compiles and links GLES 3 shaders, renders a synthetic triangle, verifies readback, and times a fixed workload. This does not translate desktop OpenGL or run Minecraft. The emulator instrumentation must pass before calling the native probe validated. Physical device tests are still required.

NDK r27 flexible page sizes are enabled, with APK and ELF alignment checks for 16 KiB compatibility. The memory suggestion reserves system/native memory and is advisory only. Microsoft registration remains unchanged. No JVM bundle or third-party renderer is imported.
