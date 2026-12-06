This directory defines the high-level concepts, business logic, and architecture of this project using markdown. It is managed by [lat.md](https://www.npmjs.com/package/lat.md) — a tool that anchors source code to these definitions. Install the `lat` command with `npm i -g lat.md` and run `lat --help`.

- [[architecture]]: the four layers, the import contract, the three entrypoints, state and threads
- [[domain]]: devices, key slots, the profile tree, `config.txt`, limits, encoding, firmware window
- [[save-and-sync]]: Connect, the Save pipeline, the sync plan, protected paths, eject, import and export
- [[device-protocol]]: HID frames, file commands, the 2020 SD dump, Pro mass storage, profile switch
- [[compiler]]: how duckyScript becomes `.dsb`, call sites, user header and stdlib, firmware coupling
- [[new-ui]]: F2: Tauri shell, React page, the core process and its JSON-lines protocol
- [[decisions]]: owner decisions and project rules: features kept, Tk frozen, goldens, compiler pin, hardware safety
