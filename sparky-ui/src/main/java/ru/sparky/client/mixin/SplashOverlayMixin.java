package ru.sparky.client.mixin;

import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.SplashOverlay;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Brand the real reload overlay without hiding or modifying its progress. */
@Mixin(SplashOverlay.class)
public abstract class SplashOverlayMixin {
    @Inject(method = "render", at = @At("TAIL"))
    private void sparkyBrand(DrawContext context, int mouseX, int mouseY, float delta, CallbackInfo ci) {
        MinecraftClient client = MinecraftClient.getInstance();
        if (client == null || client.textRenderer == null) return;
        int width = client.getWindow().getScaledWidth();
        int height = client.getWindow().getScaledHeight();
        if (width < 180 || height < 120) return;
        int x = width / 2;
        context.fill(x-82, 8, x+82, 30, 0xFFEAF7FF);
        context.fill(x-82, 28, x+82, 30, 0xFF69BFEA);
        context.drawCenteredTextWithShadow(client.textRenderer, "SPARKY | Загрузка", x, 14, 0xFF24577D);
    }
}
