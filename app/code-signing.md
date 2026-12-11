# Code signing of the release packages (F6)

`.github/workflows/app-package.yml` signs the packages of an OS only when every signing secret of that OS is set. `tools/release/signing.py` makes that choice, and the step **Choose code signing** prints `code signing: on` or `code signing: off` in each OS's job.

- No secret of an OS set: its packages are built as before, unsigned (Windows, Linux) or signed ad hoc (macOS).
- Some but not all set: the job fails at **Choose code signing** and names the missing secrets.
- All set: the packages are signed, and a check in the same job proves each signature.

Each OS has its own secrets, so you can switch on one OS at a time. These signatures are separate from the updater key (`TAURI_SIGNING_PRIVATE_KEY`, see [README.md](README.md#updater)). The updater packages are made from the signed `.app` and installer, then signed with the updater key.

| OS | Signed | Check that proves it |
|---|---|---|
| Windows | The installer, its `uninstall.exe`, the shell and the core's `duckypad_core.exe`, with Azure Artifact Signing (Tauri's `signCommand` signs every `.exe` it bundles) | `Get-AuthenticodeSignature` is `Valid` for the installer and the three installed files |
| macOS | Every binary of the core (PyInstaller, with [macos/core.entitlements](src-tauri/macos/core.entitlements), before `tauri build`), then the `.app`, which Tauri notarizes and staples | The shell and each Mach-O file under `Resources/core` name `Developer ID Application`; `spctl` says `Notarized Developer ID`; `stapler validate` passes. The same checks run on the `.app` in the `.dmg` and on the `.app.tar.gz` |
| Linux | The `.rpm`, with GPG. The `.deb` is not signed | `rpm -K` says `signatures OK` against the public half of the key |

The hardened runtime, which notarization requires, limits what a program may do. The core's entitlements lift the two limits that frozen Python programs commonly hit: they allow unsigned executable memory (for `ctypes`, which the core's HID and volume adapters use) and turn off library validation (for loading the libraries PyInstaller collected). The hello check runs the signed core before the build and again from the `.dmg`, but only a Connect on a real Mac exercises the HID code.

## Owner checklist

### 1. Buy or create

- **macOS:** join the Apple Developer Program (99 USD a year). In the developer account, create a **Developer ID Application** certificate and export it with its private key as a `.p12` file with a password. In App Store Connect, **Users and Access**, **Integrations**, create an API key with **Developer** access and download its `.p8` file. You can download it only once.
- **Windows:** create an Azure Artifact Signing account (formerly Trusted Signing; Basic plan, about 10 USD a month) and pass its identity validation. Individual developers can validate in the US and Canada only. Create a certificate profile. Create an app registration in Microsoft Entra ID with a client secret, and give it the **Artifact Signing Certificate Profile Signer** role on the account.
- **Linux:** create a GPG signing key with a passphrase. It is free:

  ```sh
  gpg --quick-generate-key "duckyPad Configurator <you@example.com>" rsa4096 sign 3y
  gpg --armor --export-secret-keys <key id> > rpm-signing.key
  ```

Keep the `.p12`, the `.p8` and the GPG key backed up outside the repository.

### 2. Set the secrets

Set every secret of an OS, or none. Set each one under **Settings**, **Secrets and variables**, **Actions**, or with `gh secret set <NAME> --repo msetsma/duckyPad-Configurator`.

| OS | Secret | Value |
|---|---|---|
| macOS | `APPLE_CERTIFICATE` | The `.p12` in base64: `openssl base64 -A -in certificate.p12` |
| macOS | `APPLE_CERTIFICATE_PASSWORD` | The `.p12` password |
| macOS | `APPLE_SIGNING_IDENTITY` | The certificate's full name, such as `Developer ID Application: Your Name (TEAMID1234)`. `security find-identity -v -p codesigning` lists it |
| macOS | `APPLE_API_ISSUER` | The issuer ID shown above the keys table in App Store Connect |
| macOS | `APPLE_API_KEY` | The key ID of the API key |
| macOS | `APPLE_API_KEY_P8` | The whole text of the `AuthKey_<key id>.p8` file |
| Windows | `AZURE_TENANT_ID` | The app registration's directory (tenant) ID |
| Windows | `AZURE_CLIENT_ID` | The app registration's application (client) ID |
| Windows | `AZURE_CLIENT_SECRET` | The client secret's value |
| Windows | `AZURE_SIGNING_ENDPOINT` | The account's endpoint, such as `https://wus2.codesigning.azure.net` |
| Windows | `AZURE_SIGNING_ACCOUNT` | The Artifact Signing account name |
| Windows | `AZURE_SIGNING_PROFILE` | The certificate profile name |
| Linux | `TAURI_SIGNING_RPM_KEY` | The whole text of `rpm-signing.key` |
| Linux | `TAURI_SIGNING_RPM_KEY_PASSPHRASE` | The key's passphrase |

### 3. Check the first signed build

1. Run the [app workflow](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/app.yml) by hand (the release dry run). It releases nothing.
2. In each OS's **package** job, **Choose code signing** must print `code signing: on`. The signed checks must run and pass: **Check the signatures of the installer and the installed files (Windows, signed)**, the signed branch of **Check the signature and the core in the .dmg (macOS)**, and **Check the .rpm signature (Linux, signed)**. A skipped check means that OS built unsigned.
3. Download the artifacts and try them on a real machine. On Windows, the installer must start with no SmartScreen warning that names an unknown publisher. On macOS, the app must open from the `.dmg` with no **Open Anyway** step. On Fedora, `sudo rpm --import <public key>` and then `rpm -K <file>.rpm` must say `signatures OK`.
4. Then update the install steps that describe unsigned packages: the Windows and macOS sections of [release-notes.md](release-notes.md), and the line about the ad-hoc signature in [README.md](README.md#release-packages).

## Open choices

These are wired one way. Each other option needs a change to `tools/release/signing.py` and `app-package.yml`.

- **Windows provider.** Wired: Azure Artifact Signing through `artifact-signing-cli`. Other option: an OV certificate in a cloud HSM, such as Azure Key Vault with `relic`, if Artifact Signing will not validate you.
- **Notarization login.** Wired: an App Store Connect API key. Other option: an Apple ID with an app-specific password and the team ID (`APPLE_ID`, `APPLE_PASSWORD`, `APPLE_TEAM_ID`).
- **Linux GPG.** Wired: only the `.rpm` is signed. Open: where to publish the public key, so that users can import it; whether to sign `SHA256SUMS.txt` too. `dpkg` does not check signatures on a `.deb` file, so signing it adds nothing until there is an apt repository.
- **The core's `.dll` and `.pyd` files on Windows.** Tauri signs only the `.exe` files it bundles. Smart App Control may want every library signed; signing them would add a step that signs `$FROZEN/dist/duckypad_core/_internal` before the build.
- **The `.dmg` itself.** The `.app` inside it is notarized and stapled, so Gatekeeper accepts it. The `.dmg` file is not notarized.
- **The Windows test build** (`build-windows-test.ps1`, [Try a Windows test build](README.md#try-a-windows-test-build)) stays unsigned.
