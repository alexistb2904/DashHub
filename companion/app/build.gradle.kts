plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.dashhub.companion"
    compileSdk = 36

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.dashhub.companion"
        minSdk = 21
        targetSdk = 36
        versionCode = 19
        versionName = "0.3.13"
        val releasesRepo = System.getenv("DASHHUB_RELEASES_REPO") ?: "alexistb2904/DashHub"
        require(releasesRepo.matches(Regex("[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")))
        buildConfigField("String", "RELEASES_REPO", "\"$releasesRepo\"")
    }

    buildFeatures { buildConfig = true }

    signingConfigs {
        create("release") {
            System.getenv("DASHHUB_ANDROID_KEYSTORE")?.let { store ->
                storeFile = file(store)
                storePassword = System.getenv("DASHHUB_ANDROID_KEYSTORE_PASSWORD")
                keyAlias = "dashhub"
                keyPassword = storePassword
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.getByName("release").takeIf { it.storeFile != null }
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("androidx.core:core-splashscreen:1.2.0")
    implementation("com.google.android.material:material:1.13.0")
    implementation("androidx.recyclerview:recyclerview:1.4.0")
    implementation("com.google.zxing:core:3.5.3")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20250107")
}
