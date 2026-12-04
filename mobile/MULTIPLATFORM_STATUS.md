# Sparky Launcher — platform status

## Desktop
- Windows 10/11 x64: existing stable desktop distribution and signed updater.
- Linux x64: experimental PyInstaller archive; CI artifact only until native-machine smoke tests, credential storage, packaging and updater are validated.
- macOS Intel/Apple Silicon: experimental DMG; CI artifact only until native-machine smoke tests, Keychain, app signing and notarization are validated.

## Android
- Native Kotlin/Jetpack Compose companion shell is being built.
- Initial scope: server directory, account entry points and project news.
- A runtime bridge interface marks the boundary for a future Minecraft runtime. It is not implemented; no Minecraft Java launch is advertised yet.
- Debug APK is a CI artifact only, not a Play Store release.

## iOS / iPadOS
- Native SwiftUI companion shell and Keychain credential-storage layer.
- Server repository and game-runtime bridge protocols are defined, but no backend adapter or Java runtime is included.
- TestFlight/App Store release requires device testing, signing, provisioning and Apple Developer distribution.
