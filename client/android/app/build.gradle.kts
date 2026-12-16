import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val jerryTargetSdk = maxOf(flutter.targetSdkVersion, 35)

android {
    namespace = "app.jerry.jerry"
    compileSdk = maxOf(flutter.compileSdkVersion, jerryTargetSdk)
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "app.jerry.jerry"
        minSdk = flutter.minSdkVersion
        // Play rejects apps whose target is behind the current requirement. Flutter's
        // value is the floor; 35 is the minimum this personal build will ship.
        targetSdk = jerryTargetSdk
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    val uploadKey = rootProject.file("play/key.properties")
    val uploadStore = rootProject.file("play/jerry-upload.jks")

    signingConfigs {
        create("release") {
            val store = System.getenv("JERRY_ANDROID_KEYSTORE")
            if (!store.isNullOrBlank()) {
                storeFile = file(store)
                storePassword = System.getenv("JERRY_ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("JERRY_ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("JERRY_ANDROID_KEY_PASSWORD")
            } else if (uploadKey.exists() && uploadStore.exists()) {
                val props = Properties()
                uploadKey.inputStream().use { props.load(it) }
                storeFile = uploadStore
                storePassword = props.getProperty("storePassword")
                keyAlias = props.getProperty("keyAlias")
                keyPassword = props.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            val store = System.getenv("JERRY_ANDROID_KEYSTORE")
            val requireRelease = System.getenv("JERRY_REQUIRE_RELEASE_SIGNING") == "1"
            val unsignedRelease = System.getenv("JERRY_UNSIGNED_RELEASE") == "1"
            val bundledUpload = uploadKey.exists() && uploadStore.exists()
            if (!store.isNullOrBlank() || bundledUpload) {
                signingConfig = signingConfigs.getByName("release")
            } else if (requireRelease) {
                throw GradleException("Release signing secrets are missing. See docs/SECURITY.md. Nothing was signed with the debug key.")
            } else if (unsignedRelease) {
                // The owner signs this file with the upload key. Do not use the debug key.
                signingConfig = null
            } else {
                // Local builds without the upload key keep the debug keystore.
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
