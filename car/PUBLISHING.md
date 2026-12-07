# Publishing the phone build to Play internal testing

Internal testing, not a public listing, and deliberately: this app is inert
without a bridge you run yourself, so a public listing would mostly collect
one-star reviews from people who have nothing to point it at. Internal
testing takes up to 100 testers by email address, installs through Play
with automatic updates, and skips the review wait.

Building a signed artifact is in [RELEASE.md](RELEASE.md) — the password
lives in one shell and nothing else. This file is the part after that.

## Before the first upload

Done once, in the Play Console.

- Create the app. Name it what the listing should say, pick a default
  language, declare it an **app** (not a game) and **free**.
- **Opt in to Play App Signing.** It is the default, and it is the
  difference between a lost keystore being an inconvenience and being the
  end of the app's ability to be updated. See the note in RELEASE.md.
- Fill in **App content**. Play requires these before any track can be
  released, internal included:
    1. **Privacy policy** — a URL. `docs/PRIVACY.md` in this repository is
       the text; host it anywhere stable that serves it publicly (GitHub
       Pages, or the raw file URL if the repository is public) and paste
       that URL in. Replace `<contact email>` in it first.
    2. **Data safety** — the answers are in the next section.
    3. **Ads** — no.
    4. **Content rating** — answer the questionnaire; everything is "no"
       for this app, which lands it in the lowest bracket.
    5. **Target audience** — 18+. Nothing here is directed at children.
    6. **Government apps / financial features / health** — no to all.
- Add an **internal testing** tester list: the email addresses of the
  Google accounts that will install it. A tester must accept the opt-in
  link once before Play will show them the app.

## Store graphics

Everything the listing needs is in `store/`, and both halves are
reproducible rather than hand-made:

- `icon-512.png` and `feature-1024x500.png` come from
  `store/make-graphics.py`, which draws the icon from the SAME two paths
  as `ic_launcher_foreground.xml`. A store icon redrawn by hand is how a
  listing ends up not quite matching the thing on the phone.
- `home.png` and `settings.png` come from `store/take-screenshots.sh`,
  taken off a running emulator: pictures of a real build rather than a
  mock-up of one.

**The screenshots are the one place a private address can escape.** The
settings page shows the owner's LAN address and the public address their
bridge answers on, one above the other, and a store listing is about as
public as a thing gets. The script's frame starts below both. If the
page layout changes, look at the output and move that number - it cannot
check itself.

Play also refuses a screenshot taller than 2:1 and a phone screen is
1:2.22, so every capture is cropped whatever else is done to it.

## Data safety answers

The honest answers, and the reasoning for each, because the form's wording
is about services and this is not one:

- **Does your app collect or share any of the required user data types?**
  **No.** Nothing reaches the developer. The only destination the app ever
  contacts is a bridge the user runs on their own hardware, at an address
  they typed in; there is no developer-operated server to collect
  anything.
- **Location, now that the app asks for it?** Still **no**, and the
  distinction is the form's own: "collect" means transmitted off the
  device. A fix here is compared with a coordinate in the app's private
  storage and then discarded - it is never sent to the bridge, never
  sent to the developer, and never written to the diagnostic log. The
  PERMISSION appears on the listing automatically, derived from the
  manifest, which is correct and is not a Data safety declaration.
  (The map button hands a coordinate to a map app the user installed
  and pressed. That is the user sending it, to a destination they
  chose, and the privacy policy says so in those words.)
- **Is data encrypted in transit?** The connection to a bridge on the home
  LAN is plain HTTP, and it is worth saying so rather than implying
  otherwise. It does not leave the house unless the owner sets up a port
  forward themselves.
- **Can users request data deletion?** Uninstalling removes everything the
  app stored; there is nothing held anywhere else.

## Each release

**If the release changes what permissions the app asks for, deal with the
published documents BEFORE the bundle.** Both of these will otherwise
contradict the APK, and both are read by people rather than by tooling:

- Push the updated `docs/PRIVACY.md`. The listing points at a URL in this
  repository, so the policy a user reads is whatever is on the remote,
  not whatever is in the working tree. 0.2.0 added a location permission
  while the hosted policy still said the app requested none, which is the
  mismatch this note exists to stop.
- Re-read the full description in `store/listing.md`. It carried a bullet
  saying "No location permission" that stopped being true the same day.

1. Bump `versionCode` in `app/build.gradle.kts` — Play refuses a code it
   has already seen. The flavour offsets look after themselves; bump the
   one in `defaultConfig`.

2. Build the signed bundle, per RELEASE.md:

        .\gradlew.bat :app:bundlePhoneRelease

   Output: `app\build\outputs\bundle\phoneRelease\app-phone-release.aab`
3. Confirm it is signed before uploading - an unsigned bundle is what a
   build with no password in the environment produces, and Play rejects it
   with a message about the upload key rather than about the password:

        keytool -printcert -jarfile `
          app\build\outputs\bundle\phoneRelease\app-phone-release.aab

   It should name `CN=Brad Allan` and print a SHA-256 fingerprint. Keep
   that fingerprint: Play shows the upload certificate it registered, and
   the two matching is what says the right keystore was used.

   NOT `jarsigner -verify`, and not `apksigner verify`. jarsigner reads a
   bundle as a stream and emits "signed in JarFile but is not signed in
   JarInputStream" for every entry - that is a complaint about entry
   ORDER, not about the signature, and it looks exactly like a failure.
   apksigner refuses outright with "Missing AndroidManifest.xml", because
   a bundle is not an APK.

4. Play Console → **Testing → Internal testing → Create new release** →
   upload the `.aab`, write what changed, **Review**, **Start rollout**.

## What is checked before a release goes out

Run these from `car/`. None of them needs the keystore password:

    .\gradlew.bat :app:testPhoneDebugUnitTest :app:lintPhoneRelease :app:bundlePhoneRelease

Then **use the release build before shipping it**, from a Git Bash shell
at the repository root:

    tools/try-release-on-emulator.sh phone

It builds the release, signs it with the standard debug key - the upload
key's password has no business in a script, and a signature means nothing
to an emulator - installs it and starts it. It also refuses outright if
the release manifest has lost its cleartext permission, which is the
fault that got all the way to a Play upload: the bridge is an HTTP server
on a home LAN, AGP injects that permission into DEBUG manifests for you,
so every build anybody had tested could reach the Pi and the first one
that could not was the one meant for shipping.

Expect an empty address box. That is a release build having no
`BRIDGE_BASE_URL` compiled in, and it is also the first run every tester
gets, so it is worth walking through rather than skipping.

And confirm the artifact carries no part of one household's setup. A
release build forces `BRIDGE_BASE_URL` and `BRIDGE_TOKEN` to empty
regardless of `bridge.properties` (see `app/build.gradle.kts`), but the
check costs nothing and the failure would be a published key to somebody's
garage:

    python - <<'EOF'
    import zipfile
    aab = "app/build/outputs/bundle/phoneRelease/app-phone-release.aab"
    with zipfile.ZipFile(aab) as z:
        bad = [n for n in z.namelist() if b"192.168." in z.read(n)]
    print("leaks:", bad or "none")
    EOF
