public final class SparkyAndroidProbe {
    public static void main(String[] args) throws Exception {
        if (Runtime.version().feature() != 21) throw new IllegalStateException("Expected Java 21");
        byte[] bytes = java.security.MessageDigest.getInstance("SHA-256")
            .digest("Sparky Android".getBytes(java.nio.charset.StandardCharsets.UTF_8));
        if (bytes.length != 32) throw new IllegalStateException("Hash failed");
        var executor = java.util.concurrent.Executors.newVirtualThreadPerTaskExecutor();
        try {
            if (executor.submit(() -> 21).get() != 21) throw new IllegalStateException("Thread failed");
        } finally {
            executor.close();
        }
        System.out.println("SPARKY_ANDROID_JAVA21_OK");
    }
}
