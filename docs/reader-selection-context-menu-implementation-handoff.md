# Reader Selection Context Menu: Android Outcome and iOS Handoff

## Status

Android and iOS selected-text customization are implemented. Android has been
smoke-tested; iOS verification follows the platform runbook in this document.

This document records the Android and iOS outcomes and the corrected
cross-platform assumptions. The detailed investigations remain in:

- `docs/android-reader-selection-context-menu.md`;
- `docs/ios-reader-selection-context-menu.md`.

For selected reader text, this handoff supersedes older statements in
`docs/external-dictionary-translation-plan.md` that require preserving every
native selection action. The selection handles and contextual presentation
remain platform-native, but the required product commands are `Dictionary`,
`Translate`, and `Copy`.

## Product Decision

Prefer an in-app or operating-system-owned surface that can be dismissed back
to the reader. Transfer the user to another app only when the platform does not
provide a suitable local surface and only after the user has made an explicit
choice.

An operating-system controller presented over ForeignWordsReader, such as
`UIReferenceLibraryViewController`, is not considered an external-app transfer.
The reader remains underneath it, shared root navigation is unchanged, and
dismissal returns to the same reader instance.

The resulting platform behavior is intentionally different:

| Entry point | Android | iOS | Can leave ForeignWordsReader? |
| --- | --- | --- | --- |
| Selected text: Dictionary | App-owned picker of installed Define and Process Text handlers; a valid remembered package may launch directly | Present `UIReferenceLibraryViewController` from the reader controller | Android: yes, after an explicit choice or a previously remembered choice. iOS: no |
| Selected text: Translate | Android translation/process-text resolution | Readium `.translate`, which delegates to the supported iOS editing action | Android: yes. iOS: normally no app handoff |
| Selected text: Copy | App-owned copy action | Readium `.copy` | No |
| Frequent Words: Dictionary | Same Android dictionary picker and remembered-package behavior | Existing `UIReferenceLibraryViewController` sheet | Android: yes. iOS: no |
| Frequent Words: Translate | Existing Android external translation flow | Existing `UIActivityViewController` share sheet | Only after the user chooses an external destination |

Do not force identical chooser mechanics across the platforms. Android exposes
public intent-handler discovery suitable for building a dictionary-app list.
iOS does not expose a general public API for enumerating installed dictionary
apps or determining that an app is a dictionary provider. An iOS clone of the
Android picker would therefore require vendor-specific URL schemes or private
contracts and is not part of this design.

## Ownership and Scope

This is platform-owned reader behavior.

- Do not change `ReaderComponent`, shared models, Decompose state, SQL,
  preprocessing, or `commonMain`.
- Keep Android framework and Readium Kotlin types in `app-android`.
- Keep UIKit and Readium Swift Toolkit types in `app-ios-swift`.
- Do not add definition or translation result models, selected-text
  persistence, clipboard persistence, analytics, or callbacks from external
  apps.
- Android's remembered dictionary package remains Android-only. Do not create
  an iOS preference merely for cross-platform symmetry.

Shared public API changes: none.

## Current Implementation Baseline

### Android: implemented

Android uses SDK 35 with min SDK 24 and Readium Kotlin 3.1.2. The current code:

- installs Readium's `selectionActionModeCallback` and exposes selected-text
  Dictionary, Translate, and Copy;
- combines `ACTION_DEFINE` and read-only `ACTION_PROCESS_TEXT` dictionary
  handlers in an app-owned picker;
- deduplicates packages while preferring the Define contract;
- requires a picker row tap even when only one handler is installed;
- optionally remembers only the selected package after a successful launch;
- rediscovers the current component and preferred intent family before every
  remembered launch;
- clears a remembered package when it is no longer discoverable or launchable;
- launches from the attached reader `Activity` without
  `FLAG_ACTIVITY_NEW_TASK`;
- retains or restores the Readium navigator when an external activity covers
  the reader, including saved-state and process-recreation paths.

The Android work must not be reimplemented as part of the iOS task. It is the
reference for product intent, not a template for iOS framework integration.

### iOS: implemented

iOS targets iOS 15.2 and pins Readium Swift Toolkit 3.8.0.

`IosEpubReaderViewController` embeds `EPUBNavigatorViewController` with
paginated preferences and configures the selected-text actions as Readium Copy,
an app-labeled Dictionary action, and an app-labeled Translate action on iOS
17.4 and later. Dictionary presents `UIReferenceLibraryViewController` over the
existing reader. Translate forwards the captured selection to `ReaderView` for
Apple's in-app translation presentation. iOS 15.2 through 17.3 retain Readium's
native system Translate action.

Frequent Words already uses two independent SwiftUI/UIKit adapters:

- Dictionary presents `UIReferenceLibraryViewController(term:)` in a sheet;
- Translate presents `UIActivityViewController(activityItems:)`.

The second surface is a share sheet, not a translation API. It may list
translation extensions, other text-processing destinations, or unrelated share
destinations according to the installed apps and system policy. It does not
transfer the user until the user selects a destination.

## Navigation and Lifecycle Assessment

### Android navigation

An Android dictionary or translation handler is another `Activity`. Starting
it from the attached reader `Activity`, without `FLAG_ACTIVITY_NEW_TASK`, keeps
the handoff associated with the current task. Back normally reveals the reader,
but Android may stop or destroy the covered process. Correct return behavior
therefore depends on both task launch flags and reader restoration:

1. do not create a detached task for the external action;
2. preserve or reconstruct the Readium navigator after Activity recreation;
3. restore the same book and persisted locator;
4. tolerate a selected provider forwarding internally to a browser.

The app cannot control another provider's internal browser redirect or back
stack. Its contract begins at explicit intent launch and resumes when its own
Activity returns or is recreated.

### iOS navigation

The iOS reader is hosted inside the existing SwiftUI/UIKit navigation
hierarchy, while `UIReferenceLibraryViewController`, the iOS translation
surface, and SwiftUI sheets are presentations over that hierarchy. Presenting
and dismissing them must not call the shared root back callback, replace the
reader component, or mutate Decompose navigation.

`IosReaderRuntime` already persists locator changes and flushes pending locator
state when the app enters the background. That is sufficient for the proposed
selected-text Dictionary and Translate paths because they do not replace the
reader. If the user chooses an external destination from the Frequent Words
share sheet, normal scene background/foreground restoration and locator
persistence provide the return path.

### Cross-platform conclusion

The universal rule is not "always open another app" or "never open another
app." It is:

1. keep the reader and root navigation authoritative;
2. use a dismissible system surface inside the app when one exists;
3. otherwise show an explicit user choice before external handoff;
4. never use a browser URL as a silent fallback;
5. persist enough reader state to survive backgrounding or process loss, but
   never persist selected text.

## Implemented iOS Behavior

### Configure Readium editing actions

Update:

`app-ios-swift/app-ios-swift/reader-platform/IosEpubReaderViewController.swift`

Construct `EPUBNavigatorViewController` with the existing paginated preference
and version-appropriate editing actions:

```swift
config: EPUBNavigatorViewController.Configuration(
    preferences: EPUBPreferences(scroll: false),
    editingActions: Self.makeEditingActions()
)
```

`makeEditingActions()` returns rights-aware Copy and the app-labeled Dictionary
action on every supported version. On iOS 17.4 and later it also returns an
app-labeled Translate action. On iOS 15.2 through 17.3 it returns Readium's
native `.translate` action.

The custom selectors are resolved through the UIKit responder chain. They
belong on `IosEpubReaderViewController`, which is the parent of the Readium
navigator.

Use Readium `.copy`, rather than writing directly to `UIPasteboard`, because
Readium applies the publication's copy restrictions. Never invoke undocumented
selectors such as `translate:` or `_translate:` directly.

Do not include `.lookup` or `.share` in the configured product actions.
Dictionary and iOS 17.4+ Translate have distinct labels and implementations.

### Present selected-text Translate

The custom Translate selector captures and trims the current Readium selection,
clears the visible selection, and invokes `onTranslationRequested`. The
`EpubNavigatorContainer` forwards that callback to `ReaderView`.

`ReaderView` owns the availability-gated SwiftUI `translationPresentation`.
It supplies no replacement callback because translated text must not modify the
EPUB. Simulator builds show `Translation unavailable` with a physical-device
testing explanation because Apple translation does not run in the iOS
Simulator. No path opens a website or external application automatically.

### Present the iOS Dictionary surface

Add this action to `IosEpubReaderViewController`:

```swift
@objc private func openDictionaryForSelection() {
    guard
        presentedViewController == nil,
        let term = navigator.currentSelection?
            .locator
            .text
            .highlight?
            .trimmingCharacters(in: .whitespacesAndNewlines),
        !term.isEmpty
    else {
        return
    }

    let controller = UIReferenceLibraryViewController(term: term)
    navigator.clearSelection()
    present(controller, animated: true)
}
```

Do not gate the action with
`UIReferenceLibraryViewController.dictionaryHasDefinition(forTerm:)`. Keeping
the command stable avoids menu flicker and lets the system reference controller
own its no-definition state. Multi-word selections are allowed.

Clear the visible selection after capturing the term and before presentation.
Do not close the reader, call root Back, or create a new shared component.

### Frequent Words decision

The selected-text change does not need to alter Frequent Words. Preserve its
current behavior during this implementation:

- Dictionary stays in-app through `UIReferenceLibraryViewController`;
- Translate opens the system share sheet and transfers only after a destination
  is selected.

For a separate product improvement, Frequent Words can reuse Apple's
`translationPresentation` on iOS 17.4 and later. Keep the current share sheet
unchanged in this implementation; do not silently open a website or a
hard-coded app. The lower-level `TranslationSession` APIs begin at iOS 18 and
are not required for the selected-text presentation.

## Failure and Compatibility Rules

- Trim only leading and trailing whitespace for Dictionary. Preserve internal
  whitespace, punctuation, and casing.
- Ignore a missing or empty selection without presenting an empty controller.
- Do not lemmatize or perform language detection in platform UI code.
- Do not persist selected text, definitions, or translations.
- On iOS 17.4 and later, the app-labeled Translate command remains eligible even
  when UIKit does not advertise the native `translate:` selector. UIKit may
  still paginate menu commands when horizontal space is limited.
- On iOS 15.2 through 17.3, Readium's native Translate remains system-controlled
  and may be omitted for the current language or device configuration.
- Apple translation requires a physical iOS device; simulator builds show a
  neutral explanation instead of attempting translation.
- System dictionaries, supported languages, and installed external handlers
  vary by device and user configuration.
- Dismissing Dictionary or Translate must leave the same book and locator
  active.
- An external app may fail, be removed, or change its handler after discovery.
  Android revalidates the remembered package; iOS has no remembered external
  dictionary target to invalidate.

## Verification

### Documentation checks

Run:

```bash
git diff --check
rg -n "Ready for implementation on Android and iOS|Neither reader currently" \
  docs --glob '!reader-selection-context-menu-implementation-handoff.md'
```

The search must not find the superseded status statements.

### iOS build

For changes to this iOS behavior, run the simulator build documented in
`docs/domains/ios-swift-product-app.md`. No shared tests are required when no
shared code changes.

Do not add a new iOS test framework solely for this UIKit/Readium integration.
Keep the behavior in a small controller method so the platform smoke checks are
the primary verification.

### iOS smoke checks

- Long-press text in an EPUB on the iOS 18.4 simulator and confirm Copy,
  Dictionary, and the app-labeled Translate command are available. Follow menu
  pagination if UIKit cannot fit every command on one page.
- Confirm Dictionary presents the system reference-library controller without
  leaving ForeignWordsReader.
- Dismiss Dictionary and confirm the same reader controller, book, page, and
  locator remain active.
- Confirm simulator Translate shows the physical-device requirement rather than
  failing silently or opening a browser.
- On a physical iOS 17.4+ device, confirm Translate opens Apple's in-app
  translation presentation and does not open a browser or third-party app.
- Confirm Copy works for an unrestricted EPUB and remains governed by Readium
  publication rights.
- Exercise single-word, multi-word, mixed-case, punctuation, and blank-edge
  selections.
- Repeat each action after dismissal to catch stale responder-chain or
  selection state.
- Background the app while a presented surface is visible, return, and verify
  the reader remains usable.
- If the simulator/device supports terminating a backgrounded app, verify that
  reopening restores the same book and last persisted locator.
- Confirm Search highlighting, reader chrome, page navigation, and Frequent
  Words actions are unchanged.
- Smoke the oldest installed iOS runtime supported by the project. If iOS 15.x
  is unavailable, report the gap instead of claiming runtime verification.

### Android regression checks

The iOS implementation must not touch Android code. A full Android rerun is not
required for an iOS-only source change, but the existing Android acceptance
contract remains:

- the dictionary picker appears before first external launch, even for one
  handler;
- checking `Always use this app` persists only after successful launch;
- a deleted or disabled remembered app is cleared and the remaining picker is
  shown;
- returning from an external provider or browser restores the same book and
  locator;
- Translate and Copy keep their existing behavior.

## Assumptions

1. "Transfer to another app" means ForeignWordsReader leaves the foreground
   because a third-party application or browser is launched. Presenting an
   Apple-owned controller inside ForeignWordsReader is not treated as a
   transfer.
2. The deployment target remains iOS 15.2 and Readium Swift Toolkit remains
   3.8.0 for this selected-text change.
3. The product needs a lookup/translation interaction, not identical provider
   selection UI on Android and iOS.
4. There is no requirement to collect a definition or translated string back
   into shared state.
5. There is no approved list of vendor-specific iOS dictionary URL schemes,
   and private APIs are not acceptable.
6. Android's remembered dictionary choice is an intentional platform feature.
   It remains global and indefinite until invalidated or application data is
   cleared.
7. The existing Frequent Words share-sheet translation fallback is unchanged;
   reusing the selected-text translation presentation there is a separate task.
8. Locator persistence is the recovery source after lifecycle interruption;
   selected text is transient and may be lost when the app backgrounds.
9. Device dictionaries, translation language support, installed extensions,
   and operating-system menus may differ by locale, OS version, and device.

## Acceptance Criteria

- Android is described as implemented rather than pending.
- The handoff no longer prohibits Android's existing remembered dictionary
  choice.
- iOS selected-text Dictionary stays inside ForeignWordsReader through
  `UIReferenceLibraryViewController`.
- iOS selected-text Translate uses a custom Readium editing action with Apple's
  in-app `translationPresentation` on iOS 17.4 and later, while iOS 15.2 through
  17.3 retain Readium's native action.
- iOS selected-text Copy continues through Readium rights enforcement.
- No iOS dictionary-app picker or vendor-specific URL scheme is added.
- No shared API, navigation state, database, or persistence contract changes.
- System/external presentation can be dismissed or returned from without
  losing the active book or locator.

## Primary References

- Apple `UIReferenceLibraryViewController`:
  <https://developer.apple.com/documentation/uikit/uireferencelibraryviewcontroller>
- Apple Translation framework:
  <https://developer.apple.com/documentation/translation/>
- Apple in-app Translation sample and platform requirements:
  <https://developer.apple.com/documentation/translation/translating-text-within-your-app>
- Apple `UIApplication.canOpenURL(_:)`:
  <https://developer.apple.com/documentation/uikit/uiapplication/canopenurl(_:)>
- Android `Intent` reference:
  <https://developer.android.com/reference/android/content/Intent>
- Readium Swift Toolkit 3.8.0 highlights:
  <https://readium.org/swift-toolkit/3.8.0/documentation/readium/highlights/>
