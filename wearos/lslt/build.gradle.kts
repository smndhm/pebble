// A Watch Face Format watch face: resources only, no code.
plugins {
    id("com.android.application") version "9.0.0"
}

android {
    enableKotlin = false
    namespace = "io.github.smndhm.lslt"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.smndhm.lslt"
        minSdk = 33
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        debug {
            isMinifyEnabled = true
        }
        release {
            isMinifyEnabled = true
            // Watch face resources are only referenced from XML: keep them all.
            isShrinkResources = false
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}
