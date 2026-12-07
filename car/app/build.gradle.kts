import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}

// Development defaults only - see bridge.properties.
//
// A RELEASE build overrides both to empty regardless of what that file
// says. A baked-in address publishes the layout of a home network to
// anybody who unzips the APK, and a baked-in token hands them a key to the
// garage. Making it a property of the build type rather than of the file
// means it cannot be forgotten: there is no version of bridge.properties
// that leaks into a release.
val bridgeProperties = Properties().apply {
    val file = rootProject.file("bridge.properties")
    if (file.exists()) {
        file.inputStream().use { load(it) }
    }
}

fun bridgeProperty(key: String, fallback: String): String {
    return bridgeProperties.getProperty(key)?.takeIf { it.isNotBlank() } ?: fallback
}

android {
    namespace = "com.bradallan.garagedoor"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.bradallan.garagedoor"
        // 29, not 31, purely so the app will install on Polestar's own
        // published emulator image (Polestar 2 HMI, Android 10). The real
        // Polestar 4 is API 33+, so this costs nothing there - it only
        // widens what we can test against.
        minSdk = 29
        // 36 because Play now refuses an upload that targets less -
        // "must target at least API level 36". Nothing here wanted it;
        // the deadline did.
        //
        // What it brings with it, and why it is survivable: Android 16
        // stops honouring an opt-out of edge-to-edge, so the window
        // draws under the status and navigation bars. Every screen here
        // is a Scaffold that applies its own padding, which is the
        // supported way through it - see MainActivity and
        // SettingsActivity, both of which were already written that way.
        targetSdk = 36
        // A sequence, not a description of the build. Play consumes a
        // version code the moment a bundle is uploaded and never
        // releases it again - discarding the draft does not give it
        // back - which is why this has already skipped one.
        versionCode = 4
        // 0.2.0 rather than 0.1.1: this is the version that asks for a
        // location permission, which is the kind of change somebody
        // reading a version number deserves to see in it.
        versionName = "0.2.0"

        buildConfigField(
            "String",
            "BRIDGE_BASE_URL",
            "\"${bridgeProperty("bridge.baseUrl", "https://garage.invalid")}\""
        )
        buildConfigField(
            "String",
            "BRIDGE_TOKEN",
            "\"${bridgeProperty("bridge.token", "")}\""
        )
    }

    // The phone build exists to de-risk the car build: identical code and
    // networking, installed somewhere far easier to reach with a debugger.
    // The only difference is whether automotive hardware is demanded.
    flavorDimensions += "formFactor"

    // Distinct version codes per flavour, because one Play listing can
    // serve both form factors and Play will not accept two uploads sharing
    // a code. The car is offset so it always sorts above the phone: when a
    // device matches both, Play installs the higher, and an automotive
    // head unit should get the automotive build.
    //
    // Bump versionCode in defaultConfig; these offsets look after
    // themselves.
    productFlavors {
        create("phone") {
            dimension = "formFactor"
            versionNameSuffix = "-phone"
            versionCode = defaultConfig.versionCode
        }
        create("car") {
            dimension = "formFactor"
            versionNameSuffix = "-car"
            versionCode = (defaultConfig.versionCode ?: 1) + 1000
        }
    }

    signingConfigs {
        create("release") {
            // Credentials come from the ENVIRONMENT, never from a file in
            // this tree.
            //
            // The conventional Android recipe is a gitignored
            // keystore.properties holding the passwords in clear. It is
            // what Google's own docs suggest and it is still a plaintext
            // password sitting in a source directory - one careless `git
            // init` and `git add .` from being committed, and copied
            // wholesale by anyone who archives the folder.
            //
            // Gradle reads ORG_GRADLE_PROJECT_<name> from the environment
            // as a project property, so these can be set for one shell and
            // vanish when it closes. Nothing is written to disk.
            //
            //   $env:ORG_GRADLE_PROJECT_storePassword = Read-Host -AsSecureString ...
            //
            // See car/RELEASE.md.
            val store = providers.gradleProperty("storePassword").orNull
            val key = providers.gradleProperty("keyPassword").orNull
            val keystore = rootProject.file(
                providers.gradleProperty("storeFile").getOrElse("../garagedoor-release.jks")
            )

            if (store != null && keystore.exists()) {
                storeFile = keystore
                storePassword = store
                keyAlias = providers.gradleProperty("keyAlias").getOrElse("garagedoor")
                // Usually the same; keytool offers to reuse the store one.
                keyPassword = key ?: store
            }
        }
    }

    buildTypes {
        debug {
            // So a debug build can be installed ALONGSIDE the one from
            // Play rather than instead of it. Signatures differ, so
            // without this the install is refused and the only way
            // through is uninstalling - which takes the token and the
            // device's enrolment with it.
            applicationIdSuffix = ".debug"
        }

        release {
            // Empty, always. The user enters an address in Settings and
            // enrols for a token; neither belongs in a shipped artifact.
            buildConfigField("String", "BRIDGE_BASE_URL", "\"\"")
            buildConfigField("String", "BRIDGE_TOKEN", "\"\"")

            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            // Unsigned unless the environment supplied a password, so a
            // checkout without credentials still builds and tests.
            if (providers.gradleProperty("storePassword").orNull != null) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")

    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")

    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
}
