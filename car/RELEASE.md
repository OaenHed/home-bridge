# Building a signed release

The signing password is never stored in this tree. Gradle reads
`ORG_GRADLE_PROJECT_<name>` from the environment as a project property, so
credentials live for the life of one shell and leave nothing behind.

## The usual way: one shell, no persistence

**On the laptop, in PowerShell**, from `car/`:

```powershell
$cred = Get-Credential -UserName garagedoor -Message "Keystore password"
$env:ORG_GRADLE_PROJECT_storePassword = $cred.GetNetworkCredential().Password
.\gradlew.bat :app:bundlePhoneRelease
```

`Get-Credential` masks the input and never echoes it. Close the window and
the variable is gone. If the key password differs from the store password,
set `ORG_GRADLE_PROJECT_keyPassword` the same way; left unset, the store
password is reused, which is what `keytool` offers by default.

Output: `app\build\outputs\bundle\phoneRelease\app-phone-release.aab`

Without `ORG_GRADLE_PROJECT_storePassword` the release build still
succeeds — it just comes out unsigned, so a checkout with no credentials
can compile and run tests.

## If typing it each time grates

Windows Credential Manager stores it under the user account, encrypted by
DPAPI, rather than as plaintext on disk. Save it once:

```powershell
Install-Module CredentialManager -Scope CurrentUser   # once
New-StoredCredential -Target garagedoor-keystore -UserName garagedoor `
  -Password (Read-Host -AsSecureString | ConvertFrom-SecureString -AsPlainText) `
  -Persist LocalMachine
```

Then before a build:

```powershell
$env:ORG_GRADLE_PROJECT_storePassword =
  (Get-StoredCredential -Target garagedoor-keystore).GetNetworkCredential().Password
```

## What NOT to do

`keystore.properties` with the password in clear is the conventional
Android recipe and is what most tutorials show. It is a plaintext password
in a source directory: one `git init` and `git add .` from being committed,
and copied by anyone who archives the folder. This project does not use it.

## Why the stakes are lower than they look

Opt in to **Play App Signing** when creating the listing. Google then holds
the real signing key and the one here becomes an *upload* key — if it is
lost or compromised, it can be reset without orphaning the app. Without it,
losing `garagedoor-release.jks` ends the app's ability to be updated
permanently: a new key means a new listing, a new URL, and every installed
copy stranded.

Back the `.jks` up somewhere that is not this machine either way.

## The keystore

Lives at the repo root, `garagedoor-release.jks`, and is matched by
`*.jks` in `.gitignore` for whenever this project gains version control.
Created with:

```powershell
keytool -genkeypair -v -keystore garagedoor-release.jks `
  -alias garagedoor -keyalg RSA -keysize 4096 -validity 10000
```
