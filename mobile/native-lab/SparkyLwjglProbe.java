import java.nio.ByteBuffer;
import org.lwjgl.Version;
import org.lwjgl.system.MemoryUtil;

public final class SparkyLwjglProbe {
    public static void main(String[] args) {
        if (Runtime.version().feature() != 21) throw new IllegalStateException("Java 21 required");
        if (args.length != 1 || !Version.getVersion().startsWith(args[0]))
            throw new IllegalStateException("Unexpected LWJGL version: " + Version.getVersion());
        ByteBuffer memory = MemoryUtil.memAlloc(64);
        try {
            if (MemoryUtil.memAddress(memory) == 0L) throw new IllegalStateException("Null native address");
            for (int i = 0; i < 64; i++) memory.put(i, (byte)(i ^ 0x5a));
            for (int i = 0; i < 64; i++) {
                if (memory.get(i) != (byte)(i ^ 0x5a)) throw new IllegalStateException("Native buffer mismatch");
            }
        } finally {
            MemoryUtil.memFree(memory);
        }
        System.out.println("SPARKY_ANDROID_LWJGL_OK " + Version.getVersion());
    }
}
