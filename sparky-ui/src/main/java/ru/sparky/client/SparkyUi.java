package ru.sparky.client;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;
import net.fabricmc.fabric.api.client.screen.v1.Screens;
import net.minecraft.client.gui.screen.TitleScreen;
import net.minecraft.client.gui.screen.GameMenuScreen;
import net.minecraft.client.gui.screen.option.OptionsScreen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;

/** Client-only enhancement retaining all original game navigation and safety dialogs. */
public final class SparkyUi implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ScreenEvents.AFTER_INIT.register((client, screen, width, height) -> {
            if (!(screen instanceof TitleScreen || screen instanceof GameMenuScreen ||
                    screen instanceof OptionsScreen) || width < 360 || height < 240) return;
            final boolean title = screen instanceof TitleScreen;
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
                if (title && width >= 600 && height >= 320) {
                    int x = width - 58;
                    int y = height / 2 + (int)(Math.sin(System.nanoTime()/500000000.0)*3);
                    draw.fill(x-16,y-10,x+16,y+12,0xFFC8E8FA);
                    draw.fill(x-20,y-5,x-16,y+6,0xFF69BFEA);
                    draw.fill(x+16,y-5,x+20,y+6,0xFF69BFEA);
                    draw.fill(x-8,y-3,x-4,y+1,0xFF17364D);
                    draw.fill(x+4,y-3,x+8,y+1,0xFF17364D);
                    draw.fill(x-3,y+5,x+3,y+7,0xFF377DAA);
                }
            });
        });
    }
}
