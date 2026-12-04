#include <jni.h>
#include <android/api-level.h>
#include <dlfcn.h>
#include <string>
#include <GLES3/gl3.h>
#include <EGL/egl.h>
#include <chrono>
#include <android/log.h>

namespace {
bool has_symbol(const char* library, const char* symbol) {
    void* handle = dlopen(library, RTLD_NOW | RTLD_LOCAL);
    if (handle == nullptr) return false;
    bool available = dlsym(handle, symbol) != nullptr;
    dlclose(handle);
    return available;
}
}

extern "C" JNIEXPORT jstring JNICALL
Java_ru_sparkylauncher_mobile_runtime_NativeBridge_probeNative(JNIEnv* env, jobject /* self */) {
#if defined(__aarch64__)
    const char* abi = "arm64-v8a";
#elif defined(__x86_64__)
    const char* abi = "x86_64";
#else
    const char* abi = "unsupported";
#endif
    // Only public Android system libraries are opened. No third-party JVM
    // binaries are loaded into ART, and no game execution is attempted.
    bool egl = has_symbol("libEGL.so", "eglGetDisplay");
    bool gles = has_symbol("libGLESv3.so", "glReadPixels");
    std::string result = std::string("JNI: ") + abi +
        "; API " + std::to_string(android_get_device_api_level()) +
        "; pointer bits " + std::to_string(sizeof(void*) * 8) +
        "; EGL " + (egl ? "OK" : "unavailable") +
        "; GLES " + (gles ? "OK" : "unavailable");
    return env->NewStringUTF(result.c_str());
}


namespace {
GLuint compile_shader(GLenum kind, const char* text) {
    GLuint shader = glCreateShader(kind);
    if (!shader) return 0;
    glShaderSource(shader, 1, &text, nullptr);
    glCompileShader(shader);
    GLint ok = GL_FALSE;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (ok != GL_TRUE) {
        glDeleteShader(shader);
        return 0;
    }
    return shader;
}
}

// Dedicated RGBA8 render target; do not rely on emulator pbuffer defaults.
extern "C" JNIEXPORT jlong JNICALL
Java_ru_sparkylauncher_mobile_runtime_NativeBridge_renderNative(JNIEnv*, jobject) {
    if (eglGetCurrentContext() == EGL_NO_CONTEXT) return -1;
    const char* vertex = R"(#version 300 es
        layout(location=0) in vec2 position;
        void main() { gl_Position = vec4(position, 0., 1.); }
    )";
    const char* fragment = R"(#version 300 es
        precision highp float;
        out vec4 color;
        void main() { color = vec4(1., 0.25, 0.5, 1.); }
    )";
    GLuint vs = compile_shader(GL_VERTEX_SHADER, vertex);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, fragment);
    if (!vs || !fs) {
        if (vs) glDeleteShader(vs);
        if (fs) glDeleteShader(fs);
        return -2;
    }
    GLuint program = glCreateProgram();
    if (!program) {
        glDeleteShader(vs);
        glDeleteShader(fs);
        return -3;
    }
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glLinkProgram(program);
    glDeleteShader(vs);
    glDeleteShader(fs);
    GLint linked = GL_FALSE;
    glGetProgramiv(program, GL_LINK_STATUS, &linked);
    if (linked != GL_TRUE) {
        glDeleteProgram(program);
        return -3;
    }
    GLuint vao = 0, vbo = 0, fbo = 0, texture = 0;
    glGenVertexArrays(1, &vao);
    glGenBuffers(1, &vbo);
    glGenFramebuffers(1, &fbo);
    glGenTextures(1, &texture);
    auto cleanup = [&]() {
        glUseProgram(0);
        glBindVertexArray(0);
        glBindBuffer(GL_ARRAY_BUFFER, 0);
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glBindTexture(GL_TEXTURE_2D, 0);
        glDeleteTextures(1, &texture);
        glDeleteFramebuffers(1, &fbo);
        glDeleteBuffers(1, &vbo);
        glDeleteVertexArrays(1, &vao);
        glDeleteProgram(program);
    };
    if (!vao || !vbo || !fbo || !texture) {
        cleanup();
        return -4;
    }
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA8, 16, 16);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
    GLenum status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
    if (status != GL_FRAMEBUFFER_COMPLETE) {
        __android_log_print(ANDROID_LOG_ERROR, "SparkyGLES", "Framebuffer status=0x%x", status);
        cleanup();
        return -7;
    }
    const GLfloat vertices[] = {-1.f,-1.f, 3.f,-1.f, -1.f,3.f};
    glBindVertexArray(vao);
    glBindBuffer(GL_ARRAY_BUFFER, vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(vertices), vertices, GL_STATIC_DRAW);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, nullptr);
    glEnableVertexAttribArray(0);
    glUseProgram(program);
    glDisable(GL_DITHER);
    glDisable(GL_BLEND);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_CULL_FACE);
    glViewport(0, 0, 16, 16);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    GLenum before = glGetError();
    if (before != GL_NO_ERROR) {
        __android_log_print(ANDROID_LOG_ERROR, "SparkyGLES", "Setup error=0x%x", before);
        cleanup();
        return -8;
    }
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glFinish();
    const auto start = std::chrono::steady_clock::now();
    for (int n = 0; n < 16; ++n) glDrawArrays(GL_TRIANGLES, 0, 3);
    glFinish();
    const auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now() - start).count();
    GLenum drawError = glGetError();
    GLubyte pixel[4] = {};
    glReadBuffer(GL_COLOR_ATTACHMENT0);
    glReadPixels(8, 8, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel);
    GLenum readError = glGetError();
    __android_log_print(ANDROID_LOG_INFO, "SparkyGLES",
        "draw=0x%x read=0x%x RGBA=%u,%u,%u,%u", drawError, readError,
        static_cast<unsigned>(pixel[0]), static_cast<unsigned>(pixel[1]),
        static_cast<unsigned>(pixel[2]), static_cast<unsigned>(pixel[3]));
    cleanup();
    if (drawError != GL_NO_ERROR || readError != GL_NO_ERROR || pixel[0] < 250 ||
        pixel[1] < 60 || pixel[1] > 68 || pixel[2] < 123 || pixel[2] > 132 ||
        pixel[3] < 250) return -5;
    return static_cast<jlong>(elapsed);
}
