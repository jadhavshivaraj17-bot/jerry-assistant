plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "app.jerry.jerry"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "app.jerry.jerry"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        create("release") {
            val store = System.getenv("JERRY_ANDROID_KEYSTORE")
            if (!store.isNullOrBlank()) {
                storeFile = file(store)
                storePassword = System.getenv("JERRY_ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("JERRY_ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("JERRY_ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            val store = System.getenv("JERRY_ANDROID_KEYSTORE")
            val requireRelease = System.getenv("JERRY_REQUIRE_RELEASE_SIGNING") == "1"
            if (!store.isNullOrBlank()) {
                signingConfig = signingConfigs.getByName("release")
            } else if (requireRelease) {
                throw GradleException("Release signing secrets are missing. See docs/SECURITY.md. Nothing was signed with the debug key.")
            } else {
                // Local and CI builds keep the debug keystore until the owner sets the secrets above.
                signingConfig = signingConfigs.getByName("debug")
            }
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}

flutter {
    source = "../.."
}
