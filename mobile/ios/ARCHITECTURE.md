# Sparky Launcher for iOS — architecture

This target is a native SwiftUI companion shell, not a Minecraft Java runtime.

- Presentation: SwiftUI views, Ice Side palette tokens.
- Domain: platform-independent server, profile and release models.
- Data: repository protocols; API transport is intentionally not connected until the Sparky Monitoring mobile API contract is defined.
- Security: Keychain credential storage uses a device-only accessibility class; never store access tokens in UserDefaults.
- Game execution: no Java Edition execution promised on iOS. A future server directory, account companion and remote/server-management features can be evaluated independently.
- Release: signed/notarized App Store or TestFlight distribution requires Apple Developer account and provisioning.
