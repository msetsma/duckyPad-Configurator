# Save and sync

Save never edits the device in place. It writes a complete new tree to a timestamped backup folder, diffs that tree against the device, and applies only the differences.

Step-by-step detail is in [[docs/user-flows.md]] section 6 and [[docs/data-model.md]] section 7.

## Connect and load

Connect finds the device, loads its tree into the model, and records what the loader could not read.

[[src/dpconfig/service_layer/connect_flow.py#connect_button_click]] scans for devices, lets the user pick one and checks the firmware. A Pro reboots into USB mass storage and the app reads the drive ([[src/dpconfig/service_layer/connect_flow.py#_load_pro]]). A 2020 streams its SD card over HID into a local mirror, `hid_dump/` ([[src/dpconfig/service_layer/connect_flow.py#_load_dp20]]). [[src/dpconfig/service_layer/connect_flow.py#open_folder]] loads a local folder with no device and asks which model it came from. [[src/dpconfig/adapters/profile_store.py#load_tree]] does the load for all three.

## Save pipeline

[[src/dpconfig/service_layer/save_flow.py#save_click]] runs these steps, and any refusal or No stops Save before the device is written.

1. Refuse a model that cannot round-trip: symlinked profile folders, too many profiles, names too long, not printable ASCII, or untrimmed. Ask before dropping keys a 2020 has no slot for.
2. Compile every key ([[src/dpconfig/service_layer/compile_service.py#compile_all_scripts]]). A compile error or an oversized `.dsb` stops Save.
3. Write the whole model into a fresh backup folder ([[src/dpconfig/adapters/profile_store.py#make_backup_dir_name]]); a name a Save in the same second took moves on to the next free second ([[src/dpconfig/service_layer/save_flow.py#make_backup_dir_name]]), so no Save writes into an older backup.
4. Make sure the target is still there ([[src/dpconfig/service_layer/save_flow.py#_ready_target]]). For a Pro this always goes through the drive wait, so the app writes to the drive with the Pro's label and not to whatever drive took its old letter.
5. Plan the sync ([[src/dpconfig/service_layer/file_sync.py#plan_sync]]). Nothing is written yet.
6. Ask before deleting profiles, and about old key files of a moved key.
7. Copy the device tree to `<backup>_device_before_save/` ([[src/dpconfig/service_layer/save_flow.py#back_up_device]]). A failed copy stops Save.
8. Apply the plan ([[src/dpconfig/service_layer/file_sync.py#apply_sync]]), then eject and reboot ([[src/dpconfig/service_layer/save_flow.py#_reboot_device]]).

After a finished Save, [[src/dpconfig/adapters/backup_retention.py#prune_backups]] deletes old backups beyond the configured count: `DUCKYPAD_BACKUP_KEEP` (else 20), or in the new app the count set in Settings ([[new-ui#New UI#Settings dialog]]).

## Sync plan

The plan is a list of file ops computed from an MD5 diff of the backup tree and the device tree, two levels deep.

[[src/dpconfig/adapters/sync_scan.py#get_file_sync_ops]] reads both trees and [[src/dpconfig/domain/sync_plan.py#plan_sync_ops]] plans from them, returning a frozen [[src/dpconfig/domain/sync_plan.py#SyncPlan]] of [[src/dpconfig/domain/file_op.py#DpFileOp]] records. Every write runs before every removal, and a changed file is copied over the old one in place. A new profile appears in `profile_info.txt` only once its folder is complete.

[[src/dpconfig/domain/sync_plan.py#is_duckypad_file]] limits the diff to names the app owns: `profile_*`, `config.txt`, `key*`, `profile_info.txt`, `user_header.txt` and keymap files, never anything containing `keymaps`. Anything else on the card is invisible to Save.

The firmware writes `state_dpp.sps` into each profile folder. [[src/dpconfig/domain/sync_plan.py#get_remove_sps_ops]] deletes it in every profile folder the sync changes, so the firmware does not restore stale state.

### Applying ops

The same plan runs over a mounted drive, a local folder or HID file commands.

[[src/dpconfig/adapters/sync_exec.py#apply_ops_msc]] copies files with `shutil` for a Pro drive or a local folder. A refused delete stops the sync with an error rather than ending in "Done!". [[src/dpconfig/adapters/sync_exec.py#apply_ops_hid]] sends the ops to a 2020 as HID file commands. After a 2020 save, [[src/dpconfig/service_layer/file_sync.py#refresh_hid_mirror]] replaces `hid_dump/` with the backup plus the protected paths.

## Load report and protected paths

Save makes the device equal to the in-memory model, except for paths the load skipped. Those are never deleted (B4).

[[src/dpconfig/adapters/load_report.py#LoadReport]] lists what the loader dropped: unparsed `config.txt` lines, key files with no config line, profile folders not listed in `profile_info.txt`, and files it could not read. Its protected paths go to the planner, which keeps those files and empties a folder around them instead of removing it. Save warns once per load and lists them.

Lost `config.txt` and `profile_info.txt` lines are still not written back, since both files are rewritten from the model. Any change to load or save is a data-loss risk; see B3, B4 and B6 in [[docs/tech-debt.md]].

## Eject and reboot

A Pro save ends with a confirmed eject, then an HID reboot. If the eject cannot be confirmed, Save sends no reboot and shows no "Done!".

[[src/dpconfig/adapters/hid_op.py#eject_drive]] picks the OS route. On Windows [[src/dpconfig/adapters/win_volume.py#eject]] flushes, locks and dismounts. On macOS and Linux [[src/dpconfig/adapters/posix_volume.py#flush]] flushes the volume before the unmount; a flushed drive counts as ejected even if the unmount fails. A timeout or failed flush raises `EjectUnconfirmedError` and leaves the edits marked unsaved. [[src/dpconfig/adapters/hid_op.py#duckypad_hid_sw_reset]] then reboots the pad, matching it by serial because the HID path can change.

## Import and export

Export writes profiles as zips in the Pro layout. Import unpacks a zip into the model.

[[src/dpconfig/service_layer/export_flow.py#save_and_zip]] re-saves every profile into a temp folder as a Pro, then zips the chosen ones as `duckyPad_Profile_<name>.zip`. [[src/dpconfig/service_layer/save_flow.py#import_profile]] checks the profile limit and name clashes; [[src/dpconfig/adapters/shared.py#unzip_to_own_directory]] caps a zip at 256 entries, 1 MB per file and 10 MB total.
