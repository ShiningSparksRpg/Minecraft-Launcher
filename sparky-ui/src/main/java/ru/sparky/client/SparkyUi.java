package ru.sparky.client;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.util.ScreenshotRecorder;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;
import net.fabricmc.fabric.api.client.screen.v1.Screens;
import net.minecraft.client.gui.screen.TitleScreen;
import net.minecraft.client.gui.screen.GameMenuScreen;
import net.minecraft.client.gui.screen.option.OptionsScreen;
import net.minecraft.client.gui.screen.world.LevelLoadingScreen;
import net.fabricmc.loader.api.FabricLoader;
import org.slf4j.LoggerFactory;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;

/** Client-only enhancement retaining all original game navigation and safety dialogs. */
public final class SparkyUi implements ClientModInitializer {
    private static boolean titleSmokeLogged = false;
    private int titleTicks = 0;
    private boolean captured = false;
    static boolean smokeEnabled() {
        return FabricLoader.getInstance().isDevelopmentEnvironment()
                && "1".equals(System.getenv("SPARKY_UI_SMOKE"));
    }

    @Override
    public void onInitializeClient() {
        if (smokeEnabled()) {
            ClientTickEvents.END_CLIENT_TICK.register(client -> {
                if (captured) return;
                if (!titleSmokeLogged || !(client.currentScreen instanceof TitleScreen)) {
                    titleTicks = 0;
                    return;
                }
                if (++titleTicks >= 100) {
                    captured = true;
                    ScreenshotRecorder.saveScreenshot(client.runDirectory, "sparky-title.png",
                            client.getFramebuffer(), 1, message -> LoggerFactory.getLogger("Sparky UI")
                                    .info("SPARKY_UI_SMOKE_CAPTURE: {}", message.getString()));
                }
            });
        }
        ScreenEvents.AFTER_INIT.register((client, screen, width, height) -> {
            if (screen instanceof LevelLoadingScreen) {
                ScreenEvents.afterRender(screen).register((current, draw, mouseX, mouseY, delta) -> {
                    draw.drawCenteredTextWithShadow(client.textRenderer, "SPARKY | Подготовка мира", width / 2, 12, 0xFFEAF7FF);
                });
                return;
            }
            if (!(screen instanceof TitleScreen || screen instanceof GameMenuScreen ||
                    screen instanceof OptionsScreen) || width < 360 || height < 240) return;
            final boolean title = screen instanceof TitleScreen;
            final boolean wideMenu = (title || screen instanceof GameMenuScreen) && width >= 400 && height >= 235;
            if (wideMenu) {
                // Relocate the existing central controls as a group. Their actions,
                // enabled state, narration and safety dialogs remain vanilla.
                int offset = Math.min(width / 6, (width - 250) / 2 - 12);
                for (var widget : Screens.getButtons(screen)) {
                    if (widget.getX() >= width / 2 - 125 && widget.getRight() <= width / 2 + 125
                            && widget.getY() >= 48 && widget.getBottom() <= height - 24
                            && widget.getX() - offset >= 10) {
                        widget.setX(widget.getX() - offset);
                    }
                }
            }
            // Keep every vanilla button, including parental restrictions and accessibility.
            // Separate Sparky hub from vanilla buttons at the top-right.
            Screens.getButtons(screen).add(ButtonWidget.builder(Text.literal("Sparky UI"),
                    button -> client.setScreen(new SparkyHub(screen)))
                    .dimensions(width - 96, 8, 88, 20).build());
            ScreenEvents.afterRender(screen).register((current, draw, mouseX, mouseY, delta) -> {
                // Compact branded corner; leave vanilla controls and title unobstructed.
                draw.fill(8, 8, 96, 29, 0xFFEAF7FF);
                draw.fill(8, 27, 96, 29, 0xFF69BFEA);
                draw.drawTextWithShadow(client.textRenderer, "SPARKY", 15, 14, 0xFF24577D);
                if (wideMenu) {
                    int cx = width - Math.max(62, width / 5);
                    int cy = height < 350 ? height / 2 + 30 : height / 2;
                    int half = width < 680 ? 54 : 80;
                    draw.fill(cx-half, cy-46, cx+half, cy+48, 0xFFEAF7FF);
                    draw.fill(cx-half, cy-46, cx+half, cy-43, 0xFF69BFEA);
                    draw.drawCenteredTextWithShadow(client.textRenderer, "SPARKY", cx, cy-34, 0xFF24577D);
                    draw.drawCenteredTextWithShadow(client.textRenderer, "Твой Minecraft", cx, cy+30, 0xFF24577D);
                    int x = cx;
                    int y = cy + (int)(Math.sin(System.nanoTime()/500000000.0)*3);
                    draw.fill(x-16,y-10,x+16,y+12,0xFFC8E8FA);
                    draw.fill(x-20,y-5,x-16,y+6,0xFF69BFEA);
                    draw.fill(x+16,y-5,x+20,y+6,0xFF69BFEA);
                    draw.fill(x-8,y-3,x-4,y+1,0xFF17364D);
                    draw.fill(x+4,y-3,x+8,y+1,0xFF17364D);
                    draw.fill(x-3,y+5,x+3,y+7,0xFF377DAA);
                }
                if (title && smokeEnabled() && !titleSmokeLogged) {
                    titleSmokeLogged = true;
                    LoggerFactory.getLogger("Sparky UI").info("SPARKY_UI_SMOKE_TITLE_RENDERED");
                }
            });
        });
    }
}
