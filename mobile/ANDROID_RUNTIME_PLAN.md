# Android Minecraft Java runtime — technical plan

The first Android APK is a native companion shell. The MinecraftRuntimeBridge is an interface only; it does not execute Minecraft.

## Required work before a playable Android build

1. Runtime resolver: select a compatible ARM64 JVM (Java 8/17/21 etc.) from the official version metadata for each Minecraft release and verify the runtime binary.
2. Game libraries: install the selected version's libraries and assets into an app-private directory, verify upstream hashes and preserve user worlds/mods.
3. Graphics: evaluate the OpenGL ES translation layer and LWJGL compatibility required by Minecraft Java; build a renderer adapter and device capability matrix.
4. Input: translate touch controls, virtual keyboard, external keyboard, mouse and controller events into game input.
5. Authentication: implement Microsoft account device authorization with short-lived tokens stored only in Android Keystore; never ask for or store Microsoft passwords.
6. Lifecycle: handle pause/resume, activity recreation, storage pressure, thermal throttling and process death.
7. Compatibility: test on physical ARM64 devices, not only emulator builds; maintain a per-version/per-GPU matrix.
8. Legal review: evaluate third-party launcher/runtime projects (including their exact license and attribution requirements) before reusing any code. Do not bundle copyrighted Minecraft game files; fetch permitted assets through the authenticated game installation flow.

## Release gate

A playable Android Java Edition release requires successful end-to-end installation, account authorization, world launch, multiplayer join, pause/resume, crash recovery and data-preservation tests on real devices. The current companion APK is not a playable Minecraft launcher.
