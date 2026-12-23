#requires -Version 7.3
# Run with pwsh -NoProfile -File. Uses only synthetic issues and a local Dolt remote.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Project = Split-Path -Parent $PSScriptRoot
$bd = (mise which bd).Trim()
# Several checks reproduce Beads 1.4.0 behaviour. Recheck them before trusting a new version.
if ((& $bd --version) -notmatch '^bd version 1\.4\.0(\s|$)') { throw "Expected bd 1.4.0, found: $(& $bd --version)" }
# git.exe is in Git\cmd from PowerShell but in Git\mingw64\bin from Git Bash.
$gitRoot = Split-Path (Get-Command git.exe).Source
while ($gitRoot -and !(Test-Path -LiteralPath "$gitRoot/bin/bash.exe")) { $gitRoot = Split-Path $gitRoot }
if (!$gitRoot) { throw 'Git for Windows bash.exe not found' }
$bash = Join-Path $gitRoot 'bin/bash.exe'
$hook = (Get-Content -Raw -LiteralPath "$Project/.claude/settings.json" | ConvertFrom-Json).hooks.SessionStart[0].hooks[0].command
if ($hook -cne 'if command -v bd >/dev/null 2>&1; then bd prime --hook-json --no-memories; fi') {
    throw 'Review the changed startup hook before running it.'
}
$codexEvents = (Get-Content -Raw -LiteralPath "$Project/.codex/hooks.json" | ConvertFrom-Json).hooks
$codexHook = $codexEvents.SessionStart[0].hooks[0]
if (($codexEvents.PSObject.Properties.Name -join ',') -cne 'SessionStart' -or
    $codexEvents.SessionStart.Count -ne 1 -or $codexEvents.SessionStart[0].hooks.Count -ne 1 -or
    $codexHook.command -cne $hook -or
    $codexHook.commandWindows -cne 'cmd /d /c "where bd >nul 2>nul || exit 0 & bd prime --hook-json --no-memories"') {
    throw 'Review the changed Codex startup hook before running it.'
}
function Confirm-Result([bool]$Passed, [string]$Name) {
    if (!$Passed) { throw "Failed - $Name" }
    Write-Output "PASS - $Name"
}
foreach ($doc in 'PRIME.md', 'README.md') {
    $rules = Get-Content -Raw -LiteralPath "$Project/.beads/$doc"
    Confirm-Result ($rules -match 'Never use `bd reclaim`') "$doc forbids bulk recovery of expired leases"
}
function Invoke-Contenders([string[]]$Paths, [string[]]$Arguments) {
    $jobs = foreach ($dir in $Paths) {
        $info = [Diagnostics.ProcessStartInfo]::new($bd)
        $info.WorkingDirectory = $dir
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $actor = "worker/$(Split-Path $dir -Leaf)"
        foreach ($arg in @('--actor', $actor) + $Arguments) {
            $info.ArgumentList.Add($arg.Replace('<actor>', $actor))
        }
        $process = [Diagnostics.Process]::Start($info)
        [pscustomobject]@{Process=$process; Out=$process.StandardOutput.ReadToEndAsync(); Err=$process.StandardError.ReadToEndAsync()}
    }
    foreach ($job in $jobs) {
        $job.Process.WaitForExit()
        [pscustomobject]@{Code=$job.Process.ExitCode; Text=$job.Out.Result + $job.Err.Result}
        $job.Process.Dispose()
    }
}
function Confirm-Rejection([string[]]$Arguments, [string]$Name, [int]$ExitCode = 1, [string]$Reason = 'assignee|assigned|claim|revision') {
    $PSNativeCommandUseErrorActionPreference = $false
    $message = & $bd @Arguments 2>&1 | Out-String
    Confirm-Result ($LASTEXITCODE -eq $ExitCode -and $message -match $Reason) $Name
}
$savedEnv = Get-ChildItem Env: | Where-Object Name -Match '^(BEADS_|BD_|DOLT_|GIT_|PATH$)'
$parent = (Resolve-Path ([IO.Path]::GetTempPath())).Path
$leaf = "bd-audit-$([guid]::NewGuid().ToString('N').Substring(0,10))"
$root = (New-Item -ItemType Directory -Path (Join-Path $parent $leaf)).FullName
Push-Location $root
try {
    foreach ($item in Get-ChildItem Env: | Where-Object Name -Match '^(BEADS_|BD_|DOLT_|GIT_)') {
        [Environment]::SetEnvironmentVariable($item.Name,$null,'Process')
    }
    $env:PATH = "$(Split-Path $bd);$env:PATH"
    # A detached metrics process can keep the temporary checkout open on Windows.
    $env:BD_DISABLE_METRICS = '1'
    $env:BD_DISABLE_EVENT_FLUSH = '1'
    $env:GIT_CONFIG_GLOBAL = "$root/test.gitconfig"
    $env:GIT_ALLOW_PROTOCOL = 'file'
    $env:GIT_CONFIG_NOSYSTEM = '1'
    git config --file $env:GIT_CONFIG_GLOBAL user.email 'test@example.invalid'
    git config --file $env:GIT_CONFIG_GLOBAL user.name 'Lab Agent'
    git config --file $env:GIT_CONFIG_GLOBAL core.hooksPath "$root/empty-hooks"
    git config --file $env:GIT_CONFIG_GLOBAL core.longpaths true
    $remote = ([uri](New-Item -ItemType Directory -Path issues).FullName).AbsoluteUri
    if (!$remote.StartsWith('file:///')) { throw 'Expected a local test directory' }
    git init -q -b main primary
    Set-Location primary
    git commit -q --allow-empty -m start
    & $bd init --prefix lab --skip-hooks --skip-agents --remote $remote --non-interactive | Out-Null
    Copy-Item -LiteralPath "$Project/.beads/PRIME.md" -Destination .beads/
    git add .beads/PRIME.md .beads/config.yaml .beads/metadata.json .beads/.gitignore
    git commit -qm 'Add test workflow'
    Confirm-Result ((git config core.hooksPath) -eq "$root/empty-hooks") 'Existing Git hook path survives'
    $target = ((& $bd dolt remote list | Out-String).Trim() -split '\s+',2)[1]
    Confirm-Result ($target -in @($remote,$remote.Replace('file:///','file://'))) 'Dolt remote is local'
    $id = & $bd create 'Fix a fixture' -t bug -d 'Synthetic issue' --silent
    $child = & $bd create 'Release' -t task -d 'Synthetic issue' --silent
    & $bd dep add $child $id | Out-Null
    & $bd dolt push | Out-Null
    git clone -q . ../secondary
    Set-Location ../secondary
    $expected = (Get-Content -Raw .beads/PRIME.md).Replace([string][char]13,'').Trim()
    $startup = [ordered]@{ Claude = { & $bash -c $hook }; Codex = { Invoke-Expression $codexHook.commandWindows } }
    foreach ($agent in $startup.Keys) {
        $prime = (& $startup[$agent] | ConvertFrom-Json).hookSpecificOutput.additionalContext
        Confirm-Result ($prime.Trim() -ceq $expected -and !(Test-Path .beads/embeddeddolt)) "$agent receives the full rules before bootstrap without creating a database"
    }
    Confirm-Result (!(& $bd where --json | ConvertFrom-Json).database_path) 'A fresh checkout can detect a missing database'
    & $bd bootstrap --yes | Out-Null
    Confirm-Result ((& $bd --readonly list --json | ConvertFrom-Json).Count -eq 2) 'Second checkout bootstraps both issues'
    Set-Location ../primary
    $workers = foreach ($key in 'a','b','c','d') {
        git worktree add -q -b "worker/$key" "../$key"
        (Resolve-Path "../$key").Path
    }
    $db = (& $bd where --json | ConvertFrom-Json).database_path
    foreach ($dir in $workers) {
        $active = (& $bd -C $dir where --json | ConvertFrom-Json).database_path
        Confirm-Result ($db -and $active -eq $db) "Shared workspace for $(Split-Path $dir -Leaf)"
    }
    $ready = (& $bd ready --unassigned --limit 0 --json | ConvertFrom-Json).id
    Confirm-Result ($id -in $ready -and $child -notin $ready) 'Blocked child is absent from the unassigned ready queue'
    & $bd --actor probe update $child --claim | Out-Null
    Confirm-Result ((& $bd show $child --json | ConvertFrom-Json)[0].assignee -eq 'probe') 'Direct claim can bypass readiness in Beads 1.4.0'
    & $bd --actor probe unclaim $child --if-assignee probe | Out-Null
    $race = Invoke-Contenders $workers @('update',$id,'--claim')
    $race | Where-Object { $_.Code -and $_.Text -notmatch 'already claimed' } | ForEach-Object { Write-Output $_.Text }
    Confirm-Result (@($race | Where-Object Code -eq 0).Count -eq 1) 'One winner among four simultaneous claims'
    Confirm-Result (@($race | Where-Object { $_.Code -eq 1 -and $_.Text -match 'already claimed' }).Count -eq 3) 'Three explicit refusals'
    $issue = (& $bd show $id --json | ConvertFrom-Json)[0]
    $winner = $issue.assignee
    Confirm-Result ($winner -match '^worker/[a-d]$' -and $issue.status -eq 'in_progress') 'Claim persisted under the winning branch'
    & $bd --actor $winner update $id --claim | Out-Null
    Confirm-Result ($LASTEXITCODE -eq 0) 'Duplicate identity reproduces a second successful claim'
    & $bd --actor $winner unclaim $id --if-assignee $winner | Out-Null
    & $bd --actor replacement update $id --claim | Out-Null
    Confirm-Rejection @('--actor',$winner,'unclaim',$id,'--if-assignee',$winner) 'Unclaim rejects the previous assignee as a guard'
    Confirm-Rejection @('--actor',$winner,'close',$id) 'Previous worker cannot close a new claim under its own identity'
    $held = (& $bd show $id --json | ConvertFrom-Json)[0]
    $observed = $held.assignee
    & $bd --actor $observed unclaim $id | Out-Null
    $released = (& $bd show $id --json | ConvertFrom-Json)[0]
    Confirm-Result ($released.status -eq 'open' -and !$released.assignee) 'Copying the current holder reproduces an incorrect release'
    Confirm-Rejection @('--actor',$winner,'close',$id,'--if-revision',"$($held.revision)") 'A revision read before a release cannot close the released issue' 13
    & $bd --actor replacement update $id --claim | Out-Null
    $before = (& $bd show $id --json | ConvertFrom-Json)[0].revision
    Confirm-Rejection @('--actor',$winner,'update',$id,'--if-assignee',$winner,'--append-notes','Stale note') 'Handoff rejects the previous assignee' 13
    & $bd --actor replacement update $id --if-assignee replacement --append-notes 'Work awaiting review' | Out-Null
    Confirm-Rejection @('--actor','replacement','close',$id,'--if-revision',"$before") 'Outdated revision cannot close a changed issue' 13
    $writes = Invoke-Contenders $workers @('create','Parallel write','-t','task','-d','Synthetic issue','--silent')
    $writes | Where-Object Code -ne 0 | ForEach-Object { Write-Output $_.Text }
    $ids = @($writes | Where-Object Code -eq 0 | ForEach-Object { $_.Text.Trim() } | Sort-Object -Unique)
    $local = & $bd list --status all --limit 0 --json | ConvertFrom-Json
    $missing = $ids | Where-Object { $_ -notin $local.id }
    Confirm-Result ($ids.Count -eq 4 -and !$missing -and $local.Count -eq 6) 'Four simultaneous creates persist exactly once each'
    & $bd -C ../secondary sync --remote origin | Out-Null
    $other = & $bd -C ../secondary list --status all --limit 0 --json | ConvertFrom-Json
    Confirm-Result ($other.Count -eq 2) 'A receiving sync alone misses unsent changes'
    $syncs = Invoke-Contenders $workers @('sync','--remote','origin')
    $syncs | Where-Object Code -ne 0 | ForEach-Object { Write-Output $_.Text }
    Confirm-Result (@($syncs | Where-Object Code -eq 0).Count -eq 4) 'Four concurrent syncs complete'
    & $bd -C ../secondary sync --remote origin | Out-Null
    $other = & $bd -C ../secondary list --status all --limit 0 --json | ConvertFrom-Json
    Confirm-Result ($other.Count -eq 6 -and ($other | Where-Object id -eq $id).assignee -eq 'replacement') 'Handoff transfers new issues and ownership'
    Confirm-Result (($other | Where-Object id -eq $id).notes -match 'Work awaiting review') 'Handoff includes the PR note'
    $revision = (& $bd -C ../secondary show $id --json | ConvertFrom-Json)[0].revision
    & $bd -C ../secondary --actor replacement close $id --reason 'Test merge' --if-revision $revision | Out-Null
    & $bd -C ../secondary sync --remote origin | Out-Null
    & $bd sync --remote origin | Out-Null
    Confirm-Result ($child -in (& $bd ready --json | ConvertFrom-Json).id) 'Closing on the other checkout unblocks release here'

    $excluded = foreach ($label in 'owner','owner-only','device','compiler-fork','firmware-fork') {
        & $bd create "Needs $label" -t task -d 'Synthetic issue' --labels $label --silent
    }
    $excluded += & $bd create 'Whole project' -t epic -d 'Synthetic issue' --silent
    $allReady = (& $bd ready --json | ConvertFrom-Json).id
    Confirm-Result (@($excluded | Where-Object { $_ -in $allReady }).Count -eq 6) 'Unfiltered ready includes work outside the code task'
    $code = & $bd ready --unassigned --exclude-type epic --exclude-label owner,owner-only --exclude-label device,compiler-fork,firmware-fork --json | ConvertFrom-Json
    Confirm-Result (!(Compare-Object ($ids + $child) $code.id)) 'Code queue contains only the five eligible tasks'

    # Runs the takeover command written in PRIME.md. Each refusal leaves every other guard satisfied.
    function Get-Takeover([string]$Id) {
        $revision = (& $bd show $Id --json | ConvertFrom-Json)[0].revision
        $command = [regex]::Match((Get-Content -Raw .beads/PRIME.md), '`bd --actor "<actor>" (update [^`]*-a "<actor>"[^`]*)`').Groups[1].Value
        [regex]::Matches($command, '"[^"]*"|\S+').Value.Trim('"').Replace('<id>',$Id).Replace('<old>','stopped').Replace('<revision>',"$revision")
    }
    $lost = & $bd create 'Abandoned work' -t task -d 'Synthetic issue' --silent
    & $bd --actor stopped update $lost --claim | Out-Null
    $unguarded = @(Get-Takeover $lost | Where-Object { $_ -notin '--if-assignee','stopped' })
    Confirm-Rejection (@('--actor','rescuer') + $unguarded) 'Takeover needs --if-assignee' 1 'cannot reassign'
    $stale = Get-Takeover $lost
    & $bd --actor stopped update $lost --append-notes 'Still working' | Out-Null
    Confirm-Rejection (@('--actor','rescuer') + $stale) 'Takeover refuses a changed revision' 13 'revision mismatch'
    & $bd --actor stopped update $lost --status blocked | Out-Null
    Confirm-Rejection (@('--actor','rescuer') + (Get-Takeover $lost)) 'Takeover refuses a changed status' 13 'status mismatch'
    & $bd --actor stopped update $lost --status in_progress | Out-Null
    & $bd --actor stopped unclaim $lost | Out-Null
    & $bd --actor other update $lost --claim | Out-Null
    Confirm-Rejection (@('--actor','rescuer') + (Get-Takeover $lost)) 'Takeover refuses a changed assignee' 13 'assignee mismatch'
    & $bd --actor other unclaim $lost | Out-Null
    & $bd --actor stopped update $lost --claim | Out-Null
    $race = Invoke-Contenders $workers[0..1] (Get-Takeover $lost)
    $issue = (& $bd show $lost --json | ConvertFrom-Json)[0]
    Confirm-Result ((($race.Code | Sort-Object) -join ',') -eq '0,13') 'One winner between two simultaneous takeovers'
    $rescuer = "worker/$(Split-Path $workers[$race[0].Code -eq 0 ? 0 : 1] -Leaf)"
    Confirm-Result ($issue.assignee -ceq $rescuer -and $issue.status -eq 'in_progress' -and
        $issue.notes -cmatch "Owner approved recovery from stopped to $rescuer`$") 'The winner holds the claim and the note names both sides'
    Confirm-Rejection @('--actor','stopped','close',$lost) 'The previous worker cannot close a recovered claim'
    & $bd --actor $rescuer close $lost --reason 'Test merge' --if-revision $issue.revision | Out-Null
    Confirm-Result ((& $bd show $lost --json | ConvertFrom-Json)[0].status -eq 'closed') 'The new holder closes a recovered claim as usual'
} finally {
    Pop-Location
    foreach ($key in 'GIT_CONFIG_GLOBAL','GIT_ALLOW_PROTOCOL','GIT_CONFIG_NOSYSTEM','BD_DISABLE_METRICS','BD_DISABLE_EVENT_FLUSH') {
        [Environment]::SetEnvironmentVariable($key,$null,'Process')
    }
    foreach ($item in $savedEnv) {
        [Environment]::SetEnvironmentVariable($item.Name,$item.Value,'Process')
    }
    if ((Resolve-Path -LiteralPath $root).Path -ceq (Join-Path $parent $leaf) -and $leaf -match '^bd-audit-[a-f0-9]{10}$') {
        for ($i=0; $i -lt 5; $i++) {
            try {
                Remove-Item -LiteralPath $root -Recurse -Force
                break
            } catch [System.IO.IOException] {
                if ($i -eq 4) { throw }
                Start-Sleep -Milliseconds 400
            }
        }
    }
}
