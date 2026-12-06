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
 * The manifest rather than BuildConfig, deliberately. What decides is
 * whether the permission was declared, and a build type is only how
 * that currently happens to be arranged: location is declared in the
 * debug manifest and nowhere else, so the shipped app requests nothing
 * and the features that need it are not offered. Reading BuildConfig
 * would be reading a proxy for the fact rather than the fact.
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
     * Whether a fence, a survey or anything else may ask where we are.
     *
     * False in the shipped app, which is what docs/PRIVACY.md says and
     * what stays true until the owner decides otherwise - a Play Data
     * safety decision, not a code change.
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
