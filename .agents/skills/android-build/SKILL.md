---
name: android-build
description: Build the ForeignWordsReader Android debug app and verify its APK when asked to compile or package Android.
---

# Android build

Run from the repository root. Read `docs/agent-harness.md` and the build/run section of `docs/domains/android-product-app.md` before acting.

1. Run `./gradlew :app-android:assembleDebug`.
2. Require a nonempty `app-android/build/outputs/apk/debug/app-android-debug.apk` produced by that successful build. Do not install or launch it as part of a build-only request.
3. Report the Gradle result and the absolute APK path. If Gradle fails, report the first relevant error and do not present an older APK as a fresh build.
