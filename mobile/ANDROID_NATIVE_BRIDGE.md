# Native Android bridge

The experimental Android branch now builds its own C++/JNI shared library for ARM64 and x86_64, using Android NDK 27.2.12479018 and CMake 3.22.1. CI inspects the packaged ELF headers and architecture. The compatibility screen calls the JNI bridge on a real device and reports Android API, pointer width and public EGL/GLES symbol availability.

This bridge is not an Android OpenJDK distribution. It does not initialize a second JVM, load a third-party libjvm, translate desktop OpenGL or launch Minecraft. Native startup and renderer integration require a reviewed runtime distribution and real-device validation. Microsoft registration remains deferred. No game files are fetched by the compatibility UI; the resumable installer is a separate component for authorized downloads.
