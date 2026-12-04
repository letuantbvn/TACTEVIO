param([string]$Destination='',[string]$MigrateFrom='',[switch]$NoShortcut,[switch]$DesktopShortcut)
$ErrorActionPreference='Stop'
if(!$Destination){
    $legacy=Join-Path $env:LOCALAPPDATA 'StreamDeskPro'
    $Destination=if((Test-Path (Join-Path $legacy 'installed_release.json')) -or (Test-Path (Join-Path $legacy 'deck.json'))){$legacy}else{Join-Path $env:LOCALAPPDATA 'TACTEVIO'}
}
$releaseDir=$PSScriptRoot
if(Test-Path (Join-Path $PSScriptRoot 'dist\release_v402.json')){$releaseDir=Join-Path $PSScriptRoot 'dist'}
$manifest=Join-Path $releaseDir 'release_v402.json'
$sig=Join-Path $releaseDir 'release_v402.sig'
if(!(Test-Path -LiteralPath $manifest -PathType Leaf) -or !(Test-Path -LiteralPath $sig -PathType Leaf)){throw 'Missing signed release'}
if((Get-Item -LiteralPath $manifest).Length -gt 65536 -or (Get-Item -LiteralPath $sig).Length -gt 1024){throw 'Release metadata too large'}
$raw=[IO.File]::ReadAllBytes($manifest)
$signature=[Convert]::FromBase64String([IO.File]::ReadAllText($sig))
$rsa=[Security.Cryptography.RSACryptoServiceProvider]::new()
try {
    $pub=New-Object Security.Cryptography.RSAParameters
    $pub.Modulus=[Convert]::FromBase64String('woU33vtjYXlzLzK8WMyr7lyVLCvkIAJsdE+EnX+95CpEbs4+/SMcZPP5ah38HAxwL2v4u9qFDiebT9q/qdEBAgqFTSh3StZvpSzQ3Y4xr8hjo4axLeWTTF/TpqACXVkhUhBc+YECdvcFCVZDeMtr1dI4v2VmMZb+udcPH506/hkNtmQs4/J1P9E/hBR0rrOl87+k6MbEz+tggvkB+8XlnQw9sR2POOQM8hTz11rC+Cr0o15kZ1y12mZMMTsXvG8Tyq+II6q86WMfEgYwdTfDd1IUNogjKDwoqEAjvo+P5hV8goARP9yA1QElDil9RBVyXgmV1vVAG2AtPYSr5s3ijC8tOq2g1ndAYckjqT1Jjqs4sROxQFPMcd1sEAKbAbS7quS7oIucq9FKs6eW8vjX45XvOUXK1yq8aR8T1VKi+1Q2sBLNc/C3HeZ1IYdwr7fRrxEQMB2jSiOUt9mPpL7qRZxDphXzaiyD1fYMVmCQZkV8nDHelCfLjGcxCgWRk0WX')
    $pub.Exponent=[Convert]::FromBase64String('AQAB')
    $rsa.ImportParameters($pub)
    if(!$rsa.VerifyData($raw,'SHA256',$signature)){throw 'Release signature invalid'}
} finally {$rsa.Dispose()}
$m=[Text.Encoding]::UTF8.GetString($raw)|ConvertFrom-Json
if($m.schema -ne 1 -or $m.product -ne 'TACTEVIO' -or $m.version -notmatch '^\d{1,4}\.\d{1,4}\.\d{1,4}$'){throw 'Invalid release metadata'}
if($m.channel -ne 'local-v38' -or [version]$m.version -ne [version]'4.0.2'){throw 'Unexpected release channel or version'}
foreach($kind in @('pc','android')){
    $entry=$m.files.$kind
    $expected=if($kind -eq 'pc'){'TACTEVIO_PC_v'+$m.version+'.exe'}else{'TACTEVIO_v'+$m.version+'.apk'}
    if($entry.name -cne $expected -or $entry.sha256 -notmatch '^[0-9a-f]{64}$'){throw 'Invalid file metadata'}
    $file=Join-Path $releaseDir $expected
    if(!(Test-Path -LiteralPath $file -PathType Leaf) -or (Get-Item -LiteralPath $file).Length -ne $entry.bytes -or (Get-FileHash -LiteralPath $file).Hash -ne $entry.sha256){throw "Hash mismatch: $kind"}
}
$dest=[IO.Path]::GetFullPath($Destination).TrimEnd('\')
if($dest.Length -le 3 -or (Test-Path (Join-Path $dest 'studio_qt.py')) -or (Test-Path (Join-Path $dest '.git'))){throw 'Choose a separate application folder, not the development project or drive root'}
if(Test-Path -LiteralPath $dest){if((Get-Item -LiteralPath $dest).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Install folder must not be a junction or symbolic link'}}
$default=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'StreamDeskPro')).TrimEnd('\')
$sha=[Security.Cryptography.SHA256]::Create()
try{$id=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($dest.ToUpperInvariant())))).Replace('-','').Substring(0,12)}finally{$sha.Dispose()}
$brandDefault=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'TACTEVIO')).TrimEnd('\')
$tag=if($dest -ieq $default){'StreamDeskPro'}elseif($dest -ieq $brandDefault){'TACTEVIO'}else{'StreamDeskPro_'+$id}
$title=if($dest -ieq $default -or $dest -ieq $brandDefault){'TACTEVIO'}else{'TACTEVIO ('+$id+')'}
$arp='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\'+$tag

$exe=Join-Path $dest 'TACTEVIO_PC.exe'
$legacyExe=Join-Path $dest 'StreamDesk_PC.exe'
if(Get-Process StreamDesk_PC*,TACTEVIO_PC* -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe -or $_.Path -eq $legacyExe}){throw 'Close installed Companion first'}
New-Item -ItemType Directory -Force $dest | Out-Null
$installed=Join-Path $dest 'installed_release.json'
$legacyOwned=$false
if((Test-Path -LiteralPath $legacyExe -PathType Leaf) -and (Test-Path -LiteralPath $installed -PathType Leaf)){
    $prior=Get-Content -LiteralPath $installed -Raw | ConvertFrom-Json
    $legacyOwned=($prior.product -eq 'Stream Desk Pro' -and $prior.files.pc.sha256 -eq (Get-FileHash -LiteralPath $legacyExe).Hash)
}
if(Test-Path $installed){$old=Get-Content $installed -Raw | ConvertFrom-Json;if([version]$old.version -gt [version]$m.version){throw 'Downgrade refused'}}
if($MigrateFrom){
    $src=[IO.Path]::GetFullPath($MigrateFrom)
    if(!(Test-Path -LiteralPath (Join-Path $src 'deck.json'))){throw 'Migration source has no deck'}
    if(Test-Path -LiteralPath (Join-Path $dest 'deck.json')){throw 'Migration requires an empty data folder; existing data is not overwritten'}
    if(Get-Process StreamDesk_PC*,TACTEVIO_PC* -ErrorAction SilentlyContinue | Where-Object {$_.Path -and $_.Path.StartsWith($src+'\',[StringComparison]::OrdinalIgnoreCase)}){throw 'Close source Companion before migration'}
    foreach($n in @('deck.json','desk_display.json','advanced_display.json','intelligent_rules.json','studio_draft.json','server.crt','server.key','devices.json','server_identity.json','connection_history.json','pairing.key','draft_recovery','fleet_registry.json','fleet_alerts.json','marketplace_registry.json','history','plugins')){
        $from=Join-Path $src $n;$to=Join-Path $dest $n
        if((Test-Path -LiteralPath $from) -and (Test-Path -LiteralPath $to)){throw "Migration collision: $n"}
    }
    foreach($n in @('deck.json','desk_display.json','advanced_display.json','intelligent_rules.json','studio_draft.json','server.crt','server.key','devices.json','server_identity.json','connection_history.json','pairing.key','draft_recovery','fleet_registry.json','fleet_alerts.json','marketplace_registry.json','history','plugins')){
        $from=Join-Path $src $n;$to=Join-Path $dest $n
        if(Test-Path -LiteralPath $from){Copy-Item -LiteralPath $from -Destination $to -Recurse}
    }
}
$temp=Join-Path $dest ('TACTEVIO_PC.'+[guid]::NewGuid().ToString('N')+'.tmp')
try{
    Copy-Item -LiteralPath (Join-Path $releaseDir $m.files.pc.name) -Destination $temp
    if((Get-FileHash -LiteralPath $temp).Hash -ne $m.files.pc.sha256){throw 'Staged binary mismatch'}
    if(Test-Path -LiteralPath $exe){
        $rollback=Join-Path $dest ('TACTEVIO_PC.'+[guid]::NewGuid().ToString('N')+'.rollback')
        [IO.File]::Replace($temp,$exe,$rollback)
        if((Get-FileHash -LiteralPath $exe).Hash -ne $m.files.pc.sha256){[IO.File]::Replace($rollback,$exe,$temp);throw 'Installed hash mismatch; restored old binary'}
        Remove-Item -LiteralPath $rollback -Force
    }else{[IO.File]::Move($temp,$exe)}
}finally{if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp -Force}}
[IO.File]::WriteAllBytes($installed,$raw)
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Uninstall_PC.ps1') -Destination (Join-Path $dest 'Uninstall_PC.ps1') -Force
# Ship the Android companion, documentation and optional integration packages.
$android=Join-Path $dest 'Android';$docs=Join-Path $dest 'Documentation';$extensions=Join-Path $dest 'dist\extensions'
foreach($dir in @($android,$docs,$extensions)){New-Item -ItemType Directory -Force $dir|Out-Null}
Copy-Item -LiteralPath (Join-Path $releaseDir $m.files.android.name) -Destination (Join-Path $android $m.files.android.name) -Force
if((Get-FileHash -LiteralPath (Join-Path $android $m.files.android.name)).Hash -ne $m.files.android.sha256){throw 'Installed APK hash mismatch'}
Copy-Item -LiteralPath $manifest -Destination (Join-Path $android 'release_v402.json') -Force
Copy-Item -LiteralPath $sig -Destination (Join-Path $android 'release_v402.sig') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README.md') -Destination (Join-Path $docs 'README.md') -Force
$extSource=Join-Path $PSScriptRoot 'extensions'
if(!(Test-Path -LiteralPath $extSource)){$extSource=Join-Path $releaseDir 'extensions'}
$extNames=@('editing_example.sdplugin','TACTEVIO_Application_Packs_v2.6.6.json','TACTEVIO_Blender_Addon_v0.2.0.zip','TACTEVIO_Figma_DevPlugin_v0.2.0.zip','TACTEVIO_Photoshop_UXP_DevPlugin_v0.2.0.zip','TACTEVIO_SCS_Telemetry_x64.dll','TACTEVIO_VSCode_v0.2.0.vsix')
foreach($n in $extNames){Copy-Item -LiteralPath (Join-Path $extSource $n) -Destination (Join-Path $extensions $n) -Force}
$menu=Join-Path ([Environment]::GetFolderPath('Programs')) ($title+'.lnk')
$desk=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($title+'.lnk')
if(!$NoShortcut -or $DesktopShortcut){
    $ws=New-Object -ComObject WScript.Shell
    foreach($path in @($(if(!$NoShortcut){$menu}),$(if($DesktopShortcut){$desk}))){
        if(!$path){continue}
        $lnk=$ws.CreateShortcut($path);$lnk.TargetPath=$exe;$lnk.WorkingDirectory=$dest;$lnk.IconLocation=$exe+',0';$lnk.Save()
    }
}
# Migrate only shortcuts/startup explicitly pointing to the old managed executable.
if($legacyOwned){
    $oldTitle=if($dest -ieq $default){'Stream Desk Pro'}else{'Stream Desk Pro ('+$id+')'}
    $ws=New-Object -ComObject WScript.Shell
    foreach($folder in @([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('DesktopDirectory'))){
        $oldLink=Join-Path $folder ($oldTitle+'.lnk')
        if((Test-Path -LiteralPath $oldLink) -and $ws.CreateShortcut($oldLink).TargetPath -ieq $legacyExe){
            $newLink=Join-Path $folder ($title+'.lnk')
            if(!$NoShortcut -or $DesktopShortcut){$lnk=$ws.CreateShortcut($newLink);$lnk.TargetPath=$exe;$lnk.WorkingDirectory=$dest;$lnk.IconLocation=$exe+',0';$lnk.Save()}
            Remove-Item -LiteralPath $oldLink -Force
        }
    }
    $startup=Join-Path ([Environment]::GetFolderPath('Startup')) 'StreamDesk.cmd'
    if(Test-Path -LiteralPath $startup -PathType Leaf){
        $startupText=Get-Content -LiteralPath $startup -Raw
        if($startupText.Contains('"'+$legacyExe+'"')){[IO.File]::WriteAllText($startup,$startupText.Replace('"'+$legacyExe+'"','"'+$exe+'"'))}
    }
    foreach($oldExt in @('StreamDesk_Application_Packs_v2.6.6.json','StreamDesk_Blender_Addon_v0.2.0.zip','StreamDesk_Figma_DevPlugin_v0.2.0.zip','StreamDesk_Photoshop_UXP_DevPlugin_v0.2.0.zip','StreamDesk_SCS_Telemetry_x64.dll','StreamDesk_VSCode_v0.2.0.vsix')){
        $oldFile=Join-Path $extensions $oldExt
        if(Test-Path -LiteralPath $oldFile -PathType Leaf){Remove-Item -LiteralPath $oldFile -Force}
    }
    Remove-Item -LiteralPath $legacyExe -Force
}
$ps=Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$uninstall=Join-Path $dest 'Uninstall_PC.ps1'
$command='"'+$ps+'" -NoProfile -File "'+$uninstall+'" -Destination "'+$dest+'" -Interactive'
$quiet='"'+$ps+'" -NoProfile -NonInteractive -File "'+$uninstall+'" -Destination "'+$dest+'"'
New-Item -Path $arp -Force | Out-Null
foreach($item in @{DisplayName=$title;DisplayVersion=$m.version;Publisher='TACTEVIO';InstallLocation=$dest;DisplayIcon=$exe+',0';UninstallString=$command;QuietUninstallString=$quiet;InstallDate=(Get-Date -Format yyyyMMdd)}.GetEnumerator()){New-ItemProperty -Path $arp -Name $item.Key -Value $item.Value -PropertyType String -Force|Out-Null}
foreach($item in @{NoModify=1;NoRepair=1;EstimatedSize=[int][Math]::Ceiling(($m.files.pc.bytes+$m.files.android.bytes)/1024)}.GetEnumerator()){New-ItemProperty -Path $arp -Name $item.Key -Value $item.Value -PropertyType DWord -Force|Out-Null}
foreach($obsolete in @('StreamDesk_v3.5.0.apk','StreamDesk_v3.5.1.apk','StreamDesk_v3.6.0.apk','StreamDesk_v3.7.0.apk','StreamDesk_v3.8.0.apk','StreamDesk_v3.8.1.apk','StreamDesk_v3.9.0.apk','release_v39.json','release_v39.sig','StreamDesk_v3.9.1.apk','release_v391.json','release_v391.sig','StreamDesk_v3.9.2.apk','release_v392.json','release_v392.sig','StreamDesk_v4.0.0.apk','release_v40.json','release_v40.sig','StreamDesk_v4.0.1.apk','release_v401.json','release_v401.sig')){
    $oldApk=Join-Path $android $obsolete
    if(Test-Path -LiteralPath $oldApk -PathType Leaf){Remove-Item -LiteralPath $oldApk -Force -ErrorAction Continue}
}
Write-Output "INSTALLED $($m.version) at $exe"
Write-Output 'No server started. Existing profiles and pairing retained.'
