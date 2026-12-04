#include <jni.h>
#include <android/api-level.h>
#include <dlfcn.h>
#include <string>
#include <GLES3/gl3.h>
#include <EGL/egl.h>
#include <chrono>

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

// Runs only in the temporary diagnostic EGL context owned by GraphicsProbe.
// No persistent rendering state or game context is modified.
extern "C" JNIEXPORT jlong JNICALL
Java_ru_sparkylauncher_mobile_runtime_NativeBridge_renderNative(JNIEnv*, jobject) {
    if (eglGetCurrentContext() == EGL_NO_CONTEXT) return -1;
    const char* vertex = R"(#version 300 es
        const vec2 p[3] = vec2[3](vec2(-1., -1.), vec2(3., -1.), vec2(-1., 3.));
        void main() { gl_Position = vec4(p[gl_VertexID], 0., 1.); }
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
    GLuint vao = 0;
    glGenVertexArrays(1, &vao);
    if (!vao) {
        glDeleteProgram(program);
        return -4;
    }
    glBindVertexArray(vao);
    glUseProgram(program);
    glViewport(0, 0, 16, 16);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    // Warm up separately, then time a tiny synthetic workload including
    // synchronization. This is not a game FPS benchmark.
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glFinish();
    const auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < 16; ++i) glDrawArrays(GL_TRIANGLES, 0, 3);
    glFinish();
    const auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now() - start).count();
    GLubyte pixel[4] = {};
    glReadPixels(8, 8, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel);
    GLenum error = glGetError();
    glUseProgram(0);
    glBindVertexArray(0);
    glDeleteVertexArrays(1, &vao);
    glDeleteProgram(program);
    if (error != GL_NO_ERROR || pixel[0] < 250 ||
        pixel[1] < 60 || pixel[1] > 68 || pixel[2] < 123 || pixel[2] > 132) return -5;
    return static_cast<jlong>(elapsed);
}
