#include <jni.h>
#include <android/api-level.h>
#include <dlfcn.h>
#include <string>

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
