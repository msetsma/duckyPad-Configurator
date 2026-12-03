# Archive: history from README.md

Moved out of [README.md](../../README.md) on 2026-12-03. History of finished work, not current guidance.

## Roadmap

```mermaid
graph LR
    S1["1. Characterization tests"]:::done --> S2["2. Quick fixes"]:::done
    S2 --> S3["3. Compiler purity"]:::done
    S3 --> S4["4. Model + codec"]:::done
    S4 --> S5["5. Device layer"]:::done
    S5 --> S6["6. Services"]:::done
    S6 --> S7["7. UI split"]:::done
    S7 --> SL["L. Layered package"]:::done
    SL --> S8["8. Background worker"]:::done
    classDef done fill:#2e7d32,color:#fff
```

| Step | What it does | Status |
|---|---|---|
| 1. Characterization tests | Golden files for the compiler, load/save trees and sync plans | Done |
| 2. Quick fixes | Isolated bug fixes behind tests (B1, B2, B3, B5, B7, B17, B23, ...) | Done |
| 3. Compiler purity | No module globals in the compiler, unique labels, logging | Done |
| 4. Model + codec | `config.txt` / `profile_info.txt` grammar in a Tk-free module; one 2020 <-> Pro key table | Done |
| 5. Device layer | HID frames with timeouts and reply checks; a pure sync planner with separate MSC/HID executors | Done |
| 6. Services | Update check and stdlib fetch with injectable HTTP and timeouts | Done |
| 7. UI split | `AppState` replaces the globals; Connect and Save move to Tk-free flows; then frames and a real `main()` ([plan](step7-ui-split-plan.md)) | Done (7.1 to 7.12) |
| L. Layered package | Move `src/` into a `dpconfig` package of domain, adapters, service layer and entrypoints ([plan](step-l-layered-layout-plan.md)) | Done (L0 to L6) |
| 8. Concurrency | One operation at a time with the input locked (8.1), repaints during the compile (8.2), a worker for the dump, load, backup and sync (8.3) and for the rest of the device I/O and the firmware check (8.4), then the startup network calls off the Tk thread (8.5) ([plan](step8-concurrency-plan.md)) | Done (8.1 to 8.6) |
