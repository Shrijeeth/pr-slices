# By kind of app

The backend is set up the same way for all of these. What changes is how the app finds it.

## Web app

- Run the dev server on this machine and its services in Docker. Send API calls through the dev server's own proxy or through nginx, so the browser sees one address and CORS never comes up.
- Behind nginx, live reload needs the WebSocket headers, which the example has, and many dev servers must be told to accept the host name.
- Variables built into the page (`VITE_`, `NEXT_PUBLIC_`, `EXPO_PUBLIC_`) are visible to everyone who opens it. No secrets there. They are read when the app is built, so restart after a change.
- Server-rendered apps have two addresses for the API: `localhost` in the browser, the service name on the server. Give each its own variable.
- Check the production build once as well. It often fails where the dev server does not.

## Mobile app

| Where the app runs | This machine is at |
|---|---|
| iOS simulator | `localhost` |
| Android emulator | `10.0.2.2`, or `localhost` after `adb reverse tcp:8080 tcp:8080` |
| Android phone on USB | `localhost`, after the same `adb reverse` |
| iPhone, or a phone on Wi-Fi | This machine's network address. The port must then be open to the network: ask first, and close it afterwards. |

- Prefer `adb reverse`. The address is then the same everywhere, and web views treat `localhost` as secure, but not `10.0.2.2`.
- Android blocks plain HTTP since version 9. Allow it for `localhost` and `10.0.2.2` only, in a network security config under `src/debug/`, so it never ships.
- iOS allows less than that by default too. If plain HTTP fails, set `NSAllowsLocalNetworking`, not `NSAllowsArbitraryLoads`. A phone also asks for permission to use the local network.
- iOS needs a Mac with Xcode. Without one, run the Android or web version and say iOS was not checked.
- **Expo:** Expo Go works until the app has native code of its own; then make a development build. `--tunnel` gives the app a public address, so ask first.
- **Flutter:** `flutter doctor` says what is missing. `flutter devices` lists where it can run.
- **Screens:** `xcrun simctl io booted screenshot ios.png`, `adb exec-out screencap -p > android.png`.

## Desktop app

- It runs on this machine, not in Docker. Only its backend goes in Docker.
- **Electron:** native modules are built for one Electron version, so install through the project's own script. Give development its own user data folder, or it will use the installed app's settings. Playwright can [open and photograph it](https://playwright.dev/docs/api/class-electron); that support is experimental.
- **Tauri:** needs Rust and each system's [web view and build tools](https://v2.tauri.app/start/prerequisites/). `tauri dev` starts the front end too. The page alone can be opened at its `devUrl`, without the parts that call Rust.
- **Native (Swift, .NET, Qt):** use the project's own build tool and toolchain version. Sign with a development identity, never the release one.
- **Sign-in:** return to `http://127.0.0.1:<port>`. The [standard](https://www.rfc-editor.org/rfc/rfc8252#section-7.3) requires providers to accept any port there.
- Say which systems you checked. One does not prove another.

## Everything else

| Kind | Setup | Prove it with |
|---|---|---|
| Command-line tool | Build it and run that build by its path. Do not install it over the user's own copy. | A real command, and one that should fail |
| Library | Its tests, and a small program that uses only the public parts | That program's output |
| Background worker | The queue in Docker, the worker outside it | One job sent, its result, and what happens when it fails twice |
| Scheduled or data job | A small sample of made-up data in the same kind of store | The output, and a second run that adds nothing twice |
| Serverless functions | The provider's local runner, with the services in Docker | One real event for each trigger |
| Browser extension | A separate browser profile, loaded unpacked | The page it changes |
| Machine learning | A small model or a saved answer. Docker on a Mac cannot use the graphics chip, so run the model outside it. | One prediction |
| Infrastructure code | A plan or dry run. Never apply. | The plan |
