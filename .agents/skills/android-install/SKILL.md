---
name: android-install
description: Install a ForeignWordsReader debug APK on a selected Android emulator, and launch it when requested.
---

# Android emulator install

Run from the repository root. Read `docs/domains/android-product-app.md` for the application id and safety rules. This skill targets an emulator; physical-device instructions remain in that runbook.

1. If the user supplied an APK, use that file. Otherwise run the `android-build` procedure and use `app-android/build/outputs/apk/debug/app-android-debug.apk`. Require a nonempty file.
2. Run `FWR_ANDROID_SERIAL="$(python3 scripts/mobile/resolve-target.py android)"`. It uses `ANDROID_SERIAL` when set; otherwise selects the sole ready emulator or boots `Pixel_6a_API_35`. Stop on errors or ambiguous targets. Use the printed serial for every subsequent adb command.
3. For the default artifact, run `FWR_ANDROID_APK="$PWD/app-android/build/outputs/apk/debug/app-android-debug.apk"`; for a supplied APK, set this variable to its absolute path. Run `adb -s "$FWR_ANDROID_SERIAL" install -r "$FWR_ANDROID_APK"` and verify with `adb -s "$FWR_ANDROID_SERIAL" shell pm path com.example.myapplication.android`.
4. If launch was requested, run `adb -s "$FWR_ANDROID_SERIAL" shell am start -n com.example.myapplication.android/.MainActivity` and confirm the process with `adb -s "$FWR_ANDROID_SERIAL" shell pidof com.example.myapplication.android`.

Never uninstall or clear app data. Report artifact path, emulator serial, install result, and launch result separately.
