import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val duskProps = Properties().apply {
    val file = project.file("duskport.properties")
    if (file.exists()) {
        file.bufferedReader(Charsets.UTF_8).use { load(it) }
    }
}

val appId = duskProps.getProperty("duskport.applicationId", "com.duskport.shell")
val appName = duskProps.getProperty("duskport.appName", "DuskPort")
val appVerCode = duskProps.getProperty("duskport.versionCode", "1").toIntOrNull() ?: 1
val appVerName = duskProps.getProperty("duskport.versionName", "1.0.0")
val targetAbi = duskProps.getProperty("duskport.abi", "arm64-v8a")
val uiTheme = duskProps.getProperty("duskport.uiTheme", "twilight_human").trim()

val keystorePath = duskProps.getProperty("duskport.keystorePath", "").trim()
val keystorePass = duskProps.getProperty("duskport.keystorePass", "")
val keyAliasProp = duskProps.getProperty("duskport.keyAlias", "")
val keyPassProp = duskProps.getProperty("duskport.keyPass", "")

android {
    namespace = "com.duskport.shell"
    compileSdk = 34

    defaultConfig {
        applicationId = appId
        minSdk = 24
        targetSdk = 34
        versionCode = appVerCode
        versionName = appVerName
        resValue("string", "app_name", appName)
        buildConfigField("String", "DUSK_UI_THEME", "\"$uiTheme\"")

        ndk {
            abiFilters.add(targetAbi)
        }
    }

    androidResources {
        noCompress += listOf("bin", "cue", "img", "chd", "pbp", "iso", "dpd")
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }

    signingConfigs {
        if (keystorePath.isNotEmpty() && file(keystorePath).exists()) {
            create("duskRelease") {
                storeFile = file(keystorePath)
                storePassword = keystorePass
                keyAlias = keyAliasProp
                keyPassword = keyPassProp
            }
        }
    }

    flavorDimensions += listOf("engine", "packMode")
    productFlavors {
        create("kirikiri") {
            dimension = "engine"
            buildConfigField("String", "DUSK_ENGINE", "\"kirikiri2\"")
            buildConfigField("String", "DUSK_NATIVE_LIB", "\"krkrsdl2\"")
        }
        create("nscripter") {
            dimension = "engine"
            buildConfigField("String", "DUSK_ENGINE", "\"nscripter\"")
            buildConfigField("String", "DUSK_NATIVE_LIB", "\"onscripter\"")
        }
        create("ps1") {
            dimension = "engine"
            buildConfigField("String", "DUSK_ENGINE", "\"ps1\"")
            buildConfigField("String", "DUSK_NATIVE_LIB", "\"pcsx_rearmed_libretro_android\"")
        }
        create("standalone") {
            dimension = "packMode"
            buildConfigField("String", "DUSK_PACK_MODE", "\"standalone\"")
        }
        create("external") {
            dimension = "packMode"
            buildConfigField("String", "DUSK_PACK_MODE", "\"external\"")
        }
    }

    sourceSets {
        getByName("kirikiri") {
            jniLibs.srcDirs("../prebuilt_jniLibs/kirikiri2")
        }
        getByName("nscripter") {
            jniLibs.srcDirs("../prebuilt_jniLibs/nscripter")
        }
        getByName("ps1") {
            jniLibs.srcDirs("../prebuilt_jniLibs/ps1")
        }
        getByName("standalone") {
            assets.srcDirs("src/standalone/assets")
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("duskRelease")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.documentfile:documentfile:1.0.1")
}
