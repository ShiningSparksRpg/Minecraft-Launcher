// Standalone JNI Invocation API smoke test. Not linked into Android ART.
#include <jni.h>
#include <dlfcn.h>
#include <iostream>
#include <string>
#include <filesystem>

using CreateVM = jint (*)(JavaVM**, void**, void*);

int main(int argc, char** argv) {
    if (argc != 2 || !std::filesystem::path(argv[1]).is_absolute()) return 2;
    void* handle = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        std::cerr << "JVM load failed: " << dlerror() << '\n';
        return 3;
    }
    auto create = reinterpret_cast<CreateVM>(dlsym(handle, "JNI_CreateJavaVM"));
    if (!create) {
        std::cerr << "JNI_CreateJavaVM unavailable\n";
        dlclose(handle);
        return 4;
    }
    JavaVM* vm = nullptr;
    JNIEnv* env = nullptr;
    char heap[] = "-Xmx128m";
    char headless[] = "-Djava.awt.headless=true";
    JavaVMOption options[2] = {{heap, nullptr}, {headless, nullptr}};
    JavaVMInitArgs args{};
    args.version = JNI_VERSION_1_8;
    args.nOptions = 2;
    args.options = options;
    args.ignoreUnrecognized = JNI_FALSE;
    if (create(&vm, reinterpret_cast<void**>(&env), &args) != JNI_OK || !vm || !env) {
        std::cerr << "JNI VM creation failed\n";
        return 5;
    }
    bool ok = false;
    jclass system = env->FindClass("java/lang/System");
    if (system && !env->ExceptionCheck()) {
        jmethodID get = env->GetStaticMethodID(system, "getProperty", "(Ljava/lang/String;)Ljava/lang/String;");
        if (get && !env->ExceptionCheck()) {
            jstring key = env->NewStringUTF("java.specification.version");
            if (key && !env->ExceptionCheck()) {
                auto value = static_cast<jstring>(env->CallStaticObjectMethod(system, get, key));
                if (value && !env->ExceptionCheck()) {
                    const char* text = env->GetStringUTFChars(value, nullptr);
                    if (text) {
                        ok = std::string(text) == "21";
                        if (ok) std::cout << "SPARKY_JNI_VM_OK Java " << text << '\n';
                        env->ReleaseStringUTFChars(value, text);
                    }
                    env->DeleteLocalRef(value);
                }
                env->DeleteLocalRef(key);
            }
        }
        env->DeleteLocalRef(system);
    }
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
        ok = false;
    }
    const jint shutdown = vm->DestroyJavaVM();
    // Do not unload a VM library in a process that has initialized it.
    if (shutdown != JNI_OK) return 7;
    return ok ? 0 : 6;
}
