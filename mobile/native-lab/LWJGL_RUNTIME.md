# Android LWJGL runtime experiment

QA 47370336609 confirmed the pinned Android OpenJDK 21.0.1-internal x86_64 runtime on a disposable Android 15 emulator with 4096-byte pages: java -version and a Java program with virtual threads and SHA-256 both passed. The two AARs and core JARs passed the independent archive audit.

This follow-up stages exact matching LWJGL 3.3.3 and 3.4.1 x86_64 core JAR/native libraries, verifies the pinned blob and audited SHA-256 again, and runs native allocation, read/write and free from Android OpenJDK. Each version runs in its own JVM process. A failing native load or native call fails QA.

This is not GLFW/window creation or Minecraft rendering. The candidate OpenJDK is based on an old Java 21.0.1 build; a maintained, patched 16 KiB-compatible runtime, license review, Android app-process integration, renderer and physical ARM64 testing are still required before shipping. No third-party binaries are committed, published or bundled.