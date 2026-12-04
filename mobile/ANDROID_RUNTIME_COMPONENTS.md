# Android game runtime preparation

This commit introduces a verified streaming game-file downloader, an ARM64 ELF / SHA-256 gate for a future pinned libjvm.so, a real GLES pixel readback diagnostic and touch-look preview. The downloader is not wired to unauthenticated UI. It is not a playable Java Edition runtime. The JVM gate only validates bytes, it does not load or execute libjvm.

Candidate upstream references for a reviewed Android JVM port: https://github.com/PojavLauncherTeam/PojavLauncher and https://github.com/AngelAuraMC/Amethyst-Android. Evaluate the Android OpenJDK port, license/attribution, build reproducibility and renderer compatibility before incorporating any code or binaries. No third-party runtime is bundled by this commit.

Next integration gates: authenticated entitlement flow, official metadata-driven classpath and assets, reviewed Android-compatible JVM and JNI startup in an isolated game process, LWJGL compatibility, graphics translation, input dispatch, real-device tests. Do not treat Linux ARM64 JDK binaries as Android binaries.
