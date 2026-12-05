package com.bradallan.garagedoor.diag

import android.content.Context
import android.content.pm.ApplicationInfo
import android.os.Build
import com.bradallan.garagedoor.BuildConfig

/**
 * Which build this is, in one line, for the top of the diagnostics panel.
 *
 * The first question about any report from a tester is "which build?",
 * and on a car there is no adb, no package manager screen and no way to
 * find out. A log of what the app did is worth much less when nobody can
 * say which app did it.
 *
 * It is shown only while diagnostics are on, beside the trace it belongs
 * to - a permanently visible version string would be furniture.
 *
 * The version and the flavour come from BuildConfig, which the build
 * wrote; the target level and the Android it is RUNNING on come from the
 * system, which is the only honest source for those. The pair matters:
 * "targets 36 on API 35" is exactly the state where Android 16's
 * behaviour changes are compiled in and not yet being enforced, and that
 * difference has explained more than one screenshot.
 */
class BuildIdentity(
    private val targetSdk: Int,
    private val runningOn: Int = Build.VERSION.SDK_INT
) {

    /**
     * Asked of the system rather than of the build file, because what
     * matters is what the platform believes it is running.
     */
    constructor(context: Context) : this(context.applicationInfo.targetSdkVersion)

    constructor(info: ApplicationInfo) : this(info.targetSdkVersion)

    fun describe(): String {
        return "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})" +
            " · ${BuildConfig.BUILD_TYPE}" +
            " · targets $targetSdk, on API $runningOn"
    }
}
