# Sparky resurspack — implementation plan

## Visual direction
- Preserve the approved Ice Side News 2 launcher shell: light ice-blue, white surfaces, soft blue shadows, centered mascot, compact header and right-side news on wide screens.
- Minecraft-facing UI uses matching pale-blue buttons, restrained white panels, blue focus/hover states and readable contrast.
- Keep vanilla assets untouched; deliver all visual changes as a separately selectable client resource pack and, only where Minecraft does not expose a resource-pack hook, a small client-side compatibility mod.

## Delivery layers
1. Resource pack: title-screen panorama, Minecraft title logo, menu button textures, widgets, pause menu and settings controls. Package per supported Minecraft resource-pack format and validate with the game's pack parser.
2. Client-side mod: optional branded loading/splash replacement only if required; no server installation, no account credential access and no gameplay advantage.
3. Launcher integration: download from a first-party HTTPS release, verify SHA-256/signature, install atomically into the selected game instance, offer enable/disable and restore vanilla assets.
4. Compatibility: separate tested pack builds for supported Minecraft versions and loaders; never advertise an untested build as compatible.

## Asset checklist
- Sparky mascot key art and title-screen panorama
- Six panorama faces with consistent lighting and composition
- Minecraft title logo treatment
- Normal, hover, focused and disabled button states
- Pause/settings panel and widget textures
- Loading/splash artwork

## Current state
Public pack name: **Sparky resurspack**. Launcher branding remains **Sparky Launcher**.

First experimental slice: original ice-blue button sprites and branded splash text for Java 1.21.11 (resource pack format 75.0). The pack is generated locally by the launcher, opt-in and installed into the selected instance. The game itself controls activation. No vanilla JAR or options.txt is modified. Six original matching pixel-art mountain panorama faces now accompany the button sprites; cube seams are covered by tests, and the polar caps use smooth azimuth-independent gradients to avoid radial streaking. Development 1.0.20 adds the existing launcher axolotl artwork as a pack icon and title badge, an original SPARKY LAUNCHER title logo, a branded loading-overlay atlas, and nine slider/checkbox/text-field sprites with the official dimensions. The standard Java Edition label is retained. The game's first startup splash may load before optional packs are enabled; the loading texture is not a guarantee of cold-start branding. Actual in-game visual QA and safe upgrade of existing installed packs remain pending.

Experimental HUD slice: original ice-blue nine-slot hotbar and transparent selection border. Official client path and size checks are mandatory; health, hunger, armor and gameplay behavior remain untouched. In-game visual acceptance remains pending.
