package ru.sparky.client;

import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;

final class SparkyHub extends Screen {
    private final Screen parent;
    private String detail = "Клиентские инструменты Sparky";

    SparkyHub(Screen parent) {
        super(Text.literal("Sparky UI"));
        this.parent = parent;
    }

    @Override
    protected void init() {
        int x = width / 2 - 100;
        int y = Math.max(50, height / 2 - 55);
        addDrawableChild(ButtonWidget.builder(Text.literal("SparkyFriends"), b ->
            detail = "Закрытый тест SparkyFriends доступен в лаунчере.")
            .dimensions(x,y,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Sparky Boost"), b ->
            detail = "Рекомендации памяти и FPS доступны в лаунчере.")
            .dimensions(x,y+24,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Sparky Repair"), b ->
            detail = "Закройте игру перед восстановлением файлов в лаунчере.")
            .dimensions(x,y+48,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Назад"), b -> close())
            .dimensions(x,y+72,200,20).build());
    }

    @Override
    public void render(DrawContext context, int mouseX, int mouseY, float delta) {
        super.render(context, mouseX, mouseY, delta);
        context.drawCenteredTextWithShadow(textRenderer, "SPARKY UI", width/2, 20, 0xFF69BFEA);
        context.drawCenteredTextWithShadow(textRenderer, detail, width/2, height-28, 0xFFEAF7FF);
    }

    @Override
    public void close() {
        if (client != null) client.setScreen(parent);
    }
}
