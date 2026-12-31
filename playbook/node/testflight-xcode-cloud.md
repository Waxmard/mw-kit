---
tool: testflight-xcode-cloud
scope: node
tier: optional
summary: "TestFlight uploads from release tags with Xcode Cloud, for Capacitor apps"
targets: ["ios/App/ci_scripts/ci_post_clone.sh", "ios/App/App.xcodeproj/xcshareddata/xcschemes/App.xcscheme", "ios/App/App.xcodeproj/xcshareddata/xcodecloud/manifest.json", "ios/.gitignore"]
detect: ["capacitor.config.*"]
---

# TestFlight delivery with Xcode Cloud

## What

Xcode Cloud archives, signs, and uploads a Capacitor app to TestFlight when a release tag appears. One script, `ci_post_clone.sh`, prepares the web build and version numbers before the archive. The local iPhone install in [capacitor.md](capacitor.md) stays separate.

## Why

- Apple manages the signing. The repo stores no certificates, App Store Connect keys, or keychain script.
- Uploads do not wait for a GitHub macOS runner.
- [release-please](../universal/releases-github.md) already creates the `v` tag, so merging the release PR is the only release step.

Xcode Cloud needs an Xcode project that is always present in Git. An Expo app that generates `ios/` cannot use this recipe unless it commits that directory.

## Config

### Xcode project

- Turn on automatic signing and set the team for every target, including extensions.
- Commit the shared `App` scheme. Remove any `App.xcscheme` line from `ios/.gitignore`.
- Set `CFBundleShortVersionString` to `$(MARKETING_VERSION)` and `CFBundleVersion` to `$(CURRENT_PROJECT_VERSION)` in every `Info.plist`.
- Set `ITSAppUsesNonExemptEncryption` in the app's `Info.plist` to match the app's real encryption use, so builds do not wait for an export compliance answer.
- Commit an up-to-date `Package.resolved`. Xcode Cloud never re-resolves packages. After a Capacitor or Swift package update, run:

```bash
xcodebuild -resolvePackageDependencies -project ios/App/App.xcodeproj -scheme App
```

If a package the project no longer uses stays in `Package.resolved`, delete the file, run the command again, and check that the other versions did not move.

### `ios/App/ci_scripts/ci_post_clone.sh`

Apple requires this file name and a `ci_scripts` directory beside the `.xcodeproj`. Make the file executable with `chmod +x`. Node comes from the repo's [`mise.toml`](../universal/mise.md).

```sh
#!/bin/sh
set -eu

cd "$CI_PRIMARY_REPOSITORY_PATH"

export HOMEBREW_NO_AUTO_UPDATE=1
export MISE_TRUSTED_CONFIG_PATHS="$CI_PRIMARY_REPOSITORY_PATH"
brew install mise
mise install node
node_dir="$(mise where node)"
export PATH="$node_dir/bin:$PATH"

npm ci
npm run build
npx cap sync ios

version="$(plutil -extract version raw -o - package.json)"
sed -i '' \
  -e "s/MARKETING_VERSION = .*;/MARKETING_VERSION = $version;/" \
  -e "s/CURRENT_PROJECT_VERSION = .*;/CURRENT_PROJECT_VERSION = $CI_BUILD_NUMBER;/" \
  ios/App/App.xcodeproj/project.pbxproj
```

The `sed` command updates every target, because an extension's version numbers must match the app's.

### Xcode Cloud workflow

Push the script and the shared scheme first. Then open the project in Xcode with that branch checked out and choose **Integrate** → **Create Workflow…**.

1. Connect only the app's own repository. Public Swift packages can stay **Not connected**; connecting one fails without admin rights on it.
2. On **Setup Complete**, choose **Close**, not **Start First Build**. That build uses Apple's `Default` workflow.
3. Choose **Integrate** → **Manage Workflows…** and edit `Default`:

| Section | Setting |
|---|---|
| General | Name `TestFlight` |
| Environment | A released Xcode version that supports the app's SDK. Add the app's public build values (`VITE_*` and similar) as environment variables. |
| Start Conditions | Delete **Branch Changes**. Add **Tag Changes** for custom tags beginning with `v`, and **Manual Start** for any branch and `v` tags. |
| Actions | Delete **Build**. Add one **Archive**: iOS, scheme `App`, distribution **App Store Connect**. |
| Post-Actions | **TestFlight Internal Testing** with the tester group |

Commit the `xcshareddata/xcodecloud/manifest.json` file that Xcode creates. It links the project to its Xcode Cloud product and holds no secrets.

Start one build by hand from the branch before relying on tags. A tag builds the script in that tag's commit, so a script fix needs a new release.

### Only when the repo has no `mise.toml`

Replace the `MISE_TRUSTED_CONFIG_PATHS`, `mise`, `node_dir`, and `PATH` lines in the script with these. Use the Node major that CI uses.

```sh
brew install node@NN   # current Node Active LTS
export PATH="$(brew --prefix node@NN)/bin:$PATH"
```

### Only when GitHub must build the web app

Use this when the web build needs data or credentials that belong in GitHub Actions, such as an imported catalog, and the repo already deploys to public hosting. GitHub publishes the prepared web files, and Xcode Cloud waits for them.

Add `.github/workflows/deploy-testflight.yml`. Set `hosting.public` in `firebase.json` to `hosting`, and replace `PROJECT_ID`.

```yaml
name: Deploy TestFlight

on:
  push:
    branches: [main]
    paths: ['CHANGELOG.md']
  workflow_dispatch: {}

permissions:
  contents: read

concurrency:
  group: deploy-testflight-main
  cancel-in-progress: false

jobs:
  build-app:
    runs-on: ubuntu-latest
    environment: preview
    steps:
      - uses: actions/checkout@v7
      - uses: jdx/mise-action@v5
      - run: npm ci
      - run: npm run build
      - name: Package web build for Xcode Cloud
        run: |
          npx cap copy ios
          mkdir -p hosting/ios
          tar -czf "hosting/ios/$GITHUB_SHA.tar.gz" \
            ios/App/App/public \
            ios/App/App/capacitor.config.json \
            ios/App/App/config.xml \
            node_modules/@capacitor/ios
      - run: npx firebase-tools deploy --only hosting --project PROJECT_ID --token "${{ secrets.FIREBASE_TOKEN }}"
```

Package every `node_modules` directory that `ios/App/CapApp-SPM/Package.swift` points to, including through its `symlinks` directory. Everything in the archive is public.

Use this script in place of the main one:

```sh
#!/bin/sh
set -eu

cd "$CI_PRIMARY_REPOSITORY_PATH"

url="https://PROJECT_ID.web.app/ios/$CI_COMMIT.tar.gz"
archive="$(mktemp)"
attempt=1
until curl -fsSL --max-time 60 -o "$archive" "$url?attempt=$attempt"; do
  if [ "$attempt" -ge 60 ]; then
    echo "No web build for $CI_COMMIT. Run Deploy TestFlight on GitHub for this commit, then rebuild." >&2
    exit 1
  fi
  echo "Waiting for the web build of $CI_COMMIT (attempt $attempt)."
  attempt=$((attempt + 1))
  sleep 15
done
tar -xzf "$archive"

version="$(plutil -extract version raw -o - package.json)"
sed -i '' \
  -e "s/MARKETING_VERSION = .*;/MARKETING_VERSION = $version;/" \
  -e "s/CURRENT_PROJECT_VERSION = .*;/CURRENT_PROJECT_VERSION = $CI_BUILD_NUMBER;/" \
  ios/App/App.xcodeproj/project.pbxproj
```

- The script waits because the release tag appears before the web build finishes. The `?attempt=` query avoids a cached 404.
- The release PR must merge with [`RELEASE_PLEASE_TOKEN`](../universal/releases-github.md#token); a merge made with `GITHUB_TOKEN` does not start this workflow.
- The next hosting deploy removes the archive. To rebuild an older commit, run Deploy TestFlight for it first, then run it on `main` again to restore the current files.

## Gotchas

- Xcode Cloud counts builds from 1 for each product. Start with an app version that has never been uploaded, or the build number can repeat an earlier upload.
- Xcode Cloud usage beyond the monthly hours in the Apple Developer Program needs a paid plan.
- Environment variables marked secret are hidden in logs, but anything the web build inlines is public in the app.
- A successful archive does not prove that TestFlight processing or installation succeeded. Check both on a device.
- When moving from a GitHub upload, delete the old signing script, its macOS job, and the `ASC_*` and `APPLE_*` secrets after the first Xcode Cloud release installs. Keep keys other jobs use, such as `APNS_*`.
