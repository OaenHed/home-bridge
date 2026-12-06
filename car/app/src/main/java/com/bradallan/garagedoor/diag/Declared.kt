package com.bradallan.garagedoor.diag

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager

/**
 * What this BUILD is allowed to ask the owner for.
 *
 * Not what has been granted - that is ContextCompat's question, asked
 * immediately before the call that needs it. This is the earlier one:
 * whether the permission appears in the manifest at all, which decides
 * whether a control that would ask for it should be drawn.
 *
 * The manifest rather than BuildConfig, deliberately: what decides is
 * whether the permission was declared, and a build type is only ever a
 * proxy for that. The proxy has already come apart once - location was
 * debug-only while a fence was being measured and is now declared in
 * the shipped app, so anything that had read BuildConfig to mean "may
 * we ask for location" would quietly have said the wrong thing.
 *
 * It is still worth asking rather than assuming. A permission can be
 * removed from a manifest, and a control that asks for one it was not
 * granted the right to request is a crash in a build nobody tested.
 *
 * It is one object because it was briefly three copies of the same
 * `getPackageInfo` call - in the survey, in a place setting and in the
 * geofence watcher - each free to disagree with the others about what
 * this build can do. Three answers to one question is the shape worth
 * removing, and an instance is also the one that says in a constructor
 * that it depends on this.
 */
class Declared(private val context: Context) {

    /**
     * Whether a fence may ask where we are.
     *
     * True in the shipped app as of the version that gained a working
     * geofence, and foreground only - there is no background location
     * permission here, which is a different product and a different
     * conversation with Play. See docs/GEOFENCE.md.
     */
    val location: Boolean
        get() = asks(Manifest.permission.ACCESS_FINE_LOCATION)

    private fun asks(permission: String): Boolean {
        return try {
            context.packageManager.getPackageInfo(
                context.packageName, PackageManager.GET_PERMISSIONS
            ).requestedPermissions?.contains(permission) == true
        } catch (missing: PackageManager.NameNotFoundException) {
            // Asking the package manager about our own package. If this
            // happens the app is not installed, which it manifestly is.
            false
        }
    }
}
