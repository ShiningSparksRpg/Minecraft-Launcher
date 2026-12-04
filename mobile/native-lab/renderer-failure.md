# QA 47364769698 renderer failure
The connected test's XML recorded successful GLES pixel readback, followed by JNI shader ERROR -5. This code did not distinguish GL errors from unexpected color, so the exact underlying cause is not yet established. The next test uses an explicit vertex buffer, RGBA8 framebuffer, disables dithering and records separate setup, drawing and readback results. The pixel acceptance check remains mandatory.

The JNI lab (47365476446) successfully created a desktop Linux Java 21 VM, and its Android APK compilation passed. The native Android VM is still not bundled. The independent Apple Silicon job remains untouched.
