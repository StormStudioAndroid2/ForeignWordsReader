---
name: android-test
description: Run ForeignWordsReader Android UI instrumentation tests on an emulator and report the actual test result.
---

# Android emulator test

Run from the repository root. Read `docs/agent-harness.md` and the verification section of `docs/domains/android-product-app.md`.

1. If shared behavior changed, run `./gradlew :shared:jvmTest` as required by the domain verification matrix.
2. Run `python3 scripts/mobile/run-android-ui-test.py`. It selects `ANDROID_SERIAL`, the sole ready emulator, or boots `Pixel_6a_API_35`; builds the app and test APKs; installs both with `adb -s`; and runs `AndroidJUnitRunner` only on the selected serial.
3. Require the runner's `OK (N tests)` result and the generated JSON report under `app-android/build/test-results/manual/`. The runner verifies that the app remains installed after the test. If the command fails, inspect its focused output and logcat for the selected serial.

Do not use `connectedDebugAndroidTest` on a data-bearing emulator: its cleanup can uninstall the app. Report the emulator serial, test count and report path. A successful app launch alone is not a passed test. Never uninstall or clear app data.
