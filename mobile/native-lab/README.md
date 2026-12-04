# JNI JVM laboratory
This branch tests the actual JNI Invocation API by creating a Java 21 VM from C++ in a standalone Linux process and retrieving its version. The probe is deliberately NOT packaged in the Android APK or executed inside ART. It is not a test of Android OpenJDK. The Android branch continues to validate its renderer separately.

The OpenJDK Android candidate is pinned to the archived PojavLauncherTeam buildjre17-21 source revision, whose workflow declares Java 17/21 and aarch64. The legacy README does not reliably document this branch's toolchain; build scripts and all dependency revisions need review. No upstream artifacts have been approved, downloaded or imported. This is a source provenance record, not an endorsement of security or redistributability.

The mobile prototype now has W/A/S/D and jump touch controls with release on gesture cancellation. No events are dispatched to Minecraft until a native input backend exists. No changes to Microsoft authentication or Windows releases.
