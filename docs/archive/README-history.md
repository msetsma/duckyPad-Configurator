# Archive: history from docs/README.md

Moved out of [docs/README.md](../README.md) on 2026-12-03. History of finished work, not current guidance.

## System overview

History: at `e8d5d58` the module built the whole Tk UI at import time, refreshed the stdlib and checked GitHub for an app update while importing, and had no `main()`. Save, Connect, the compile loop and the firmware window lived in `duckypad_config.py`, and the sync planner was `my_compare.py`.

## Glossary: `state_dpp.sps`

Until the B104 fix the delete used the name `state.sps` from old firmware and missed it.

at `e8d5d58` it was `my_compare.py:168-180`

## Glossary: `dp_type` / `DuckyPadDevice` / `AppState.session.device`

(`THIS_DUCKYPAD` before step 7.5a; class `hid_common.dp_type` until step L1a moved it to `device_model.DuckyPadDevice`, whose `str()` still starts `dp_type(`)

## Glossary: `DpFileOp`

It was `shared.dp_file_op`; since step L1b it is `file_op.DpFileOp`, whose `str()` still starts `dp_file_op(`.

## Glossary: ds_line

At `e8d5d58`, `compile_all_scripts` passed one dict to both the press and the release compile (`duckypad_config.py:895-903`), so release-script imports ended up positive again (B2). Since step 2 every compile flips a fresh copy: `compile_service.compile_save_listing` compiles each script with its own `copy.deepcopy` of the import dict (built once per Save since step 6), and `dsvm_make_bytecode._make_dsb` deep-copies the dict it is given as well.

## Inline history notes (sentence-level pass, 2026-12-03)

### duckyPad Configurator: engineering documentation (intro)

- The audit was first written by reading the code at commit `e8d5d58` (branch `docs/audit-repo-architecture`, app version string `4.0.2`) and has been kept up to date through the refactor (app version string now `4.0.3`, `duckypad_config.THIS_VERSION_NUMBER`).

### Index

- `device_model.DuckyPadDevice` since step L1a
- `file_op.DpFileOp` since step L1b

### System overview

- `src/duckypad_config.py`, an entry shim since step L5b
- since step 7.10 importing the module builds nothing
- whose footer starts the update check on another one (step 8.5, launch flow in `user-flows.md`)
- the worker for Connect's and Save's blocking file, sync, device and firmware-check calls (steps 8.3 and 8.4)
- Connect, Save, Import and Export run one at a time with the window's input locked (step 8.1, [step8-concurrency-plan.md](step8-concurrency-plan.md)).
