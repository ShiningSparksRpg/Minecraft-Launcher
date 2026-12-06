package ru.sparky.client;

import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.Proxy;
import java.util.concurrent.CompletableFuture;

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
            openFriends())
            .dimensions(x,y,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Sparky Boost"), b ->
            detail = diagnostics())
            .dimensions(x,y+24,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Sparky Repair"), b ->
            copyDiagnostics())
            .dimensions(x,y+48,200,20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Назад"), b -> close())
            .dimensions(x,y+72,200,20).build());
    }

    private void openFriends() {
        String token = System.getenv("SPARKY_FRIENDS_TOKEN");
        String rawPort = System.getenv("SPARKY_FRIENDS_PORT");
        if (client == null || token == null || rawPort == null) {
            detail = "Запустите игру через Sparky Launcher с включённым Sparky UI.";
            return;
        }
        detail = "Открываем SparkyFriends в лаунчере...";
        CompletableFuture.supplyAsync(() -> {
            HttpURLConnection connection = null;
            try {
                int port = Integer.parseInt(rawPort);
                if (port < 1 || port > 65535) return false;
                connection = (HttpURLConnection) URI.create("http://127.0.0.1:" + port + "/friends")
                        .toURL().openConnection(Proxy.NO_PROXY);
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(2000);
                connection.setReadTimeout(2000);
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Authorization", "Bearer " + token);
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(0);
                connection.getOutputStream().close();
                return connection.getResponseCode() == 204;
            } catch (Exception ignored) {
                return false;
            } finally {
                if (connection != null) connection.disconnect();
            }
        }).thenAccept(ok -> {
            if (client != null) client.execute(() -> detail = ok
                    ? "SparkyFriends открыт в лаунчере (локальный тест)."
                    : "Лаунчер недоступен. Откройте SparkyFriends вручную.");
        });
    }

    private String diagnostics() {
        Runtime runtime = Runtime.getRuntime();
        long used = (runtime.totalMemory() - runtime.freeMemory()) / 1048576L;
        long max = runtime.maxMemory() / 1048576L;
        int fps = client == null ? 0 : client.getCurrentFps();
        return "FPS: " + fps + " | JVM: " + used + "/" + max + " MiB";
    }

    private void copyDiagnostics() {
        if (client == null) return;
        client.keyboard.setClipboard("Sparky UI / Minecraft 1.21.11\n" + diagnostics()
                + "\nJava: " + System.getProperty("java.version")
                + "\nClose Minecraft before repairing game files in Sparky Launcher.");
        detail = "Диагностика скопирована. Восстановление — после выхода из игры.";
    }

    @Override
    public void render(DrawContext context, int mouseX, int mouseY, float delta) {
        super.render(context, mouseX, mouseY, delta);
        context.drawCenteredTextWithShadow(textRenderer, "SPARKY UI", width/2, 20, 0xFF69BFEA);
        context.drawCenteredTextWithShadow(textRenderer, textRenderer.trimToWidth(detail, Math.max(1,width-20)), width/2, height-28, 0xFFEAF7FF);
    }

    @Override
    public void close() {
        if (client != null) client.setScreen(parent);
    }
}
