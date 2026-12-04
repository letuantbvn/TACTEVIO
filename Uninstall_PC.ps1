param([string]$Destination='',[switch]$NoShortcut,[switch]$Interactive)
$ErrorActionPreference='Stop'
if(!$Destination){
    $legacy=Join-Path $env:LOCALAPPDATA 'StreamDeskPro'
    $Destination=if((Test-Path (Join-Path $legacy 'installed_release.json')) -or (Test-Path (Join-Path $legacy 'deck.json'))){$legacy}else{Join-Path $env:LOCALAPPDATA 'TACTEVIO'}
}
try {
    if($Interactive){
        Add-Type -AssemblyName System.Windows.Forms
        $answer=[Windows.Forms.MessageBox]::Show('Remove TACTEVIO? Your decks, drafts, history, pairing and plugins will be retained.','TACTEVIO - Uninstall',[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Question)
        if($answer -ne [Windows.Forms.DialogResult]::Yes){exit 0}
    }
    $dest=[IO.Path]::GetFullPath($Destination).TrimEnd('\');$exe=Join-Path $dest 'TACTEVIO_PC.exe'
    if($dest.Length -le 3 -or (Test-Path (Join-Path $dest '.git')) -or (Test-Path (Join-Path $dest 'studio_qt.py'))){throw 'Not an installed application folder'}
    if(Get-Process TACTEVIO_PC* -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $exe}){throw 'Close Companion first, including the system tray.'}
    $default=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'StreamDeskPro')).TrimEnd('\')
    $sha=[Security.Cryptography.SHA256]::Create()
    try{$id=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($dest.ToUpperInvariant())))).Replace('-','').Substring(0,12)}finally{$sha.Dispose()}
    $brandDefault=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'TACTEVIO')).TrimEnd('\')
$tag=if($dest -ieq $default){'StreamDeskPro'}elseif($dest -ieq $brandDefault){'TACTEVIO'}else{'StreamDeskPro_'+$id}
    $title=if($dest -ieq $default -or $dest -ieq $brandDefault){'TACTEVIO'}else{'TACTEVIO ('+$id+')'}
    $arp='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\'+$tag
    $managed=@('TACTEVIO_PC.exe','installed_release.json','Android\StreamDesk_v3.5.0.apk','Android\StreamDesk_v3.5.1.apk','Android\StreamDesk_v3.6.0.apk','Android\StreamDesk_v3.7.0.apk','Android\StreamDesk_v3.8.0.apk','Android\StreamDesk_v3.8.1.apk','Android\StreamDesk_v3.9.0.apk','Android\release_v39.json','Android\release_v39.sig','Android\release_v391.json','Android\release_v391.sig','Android\StreamDesk_v3.9.1.apk','Android\StreamDesk_v3.9.2.apk','Android\release_v392.json','Android\release_v392.sig','Android\StreamDesk_v4.0.0.apk','Android\release_v40.json','Android\release_v40.sig','Android\TACTEVIO_v4.0.2.apk','Android\release_v402.json','Android\release_v402.sig','Android\StreamDesk_v4.0.1.apk','Android\release_v401.json','Android\release_v401.sig','Documentation\README.md','dist\extensions\editing_example.sdplugin','dist\extensions\TACTEVIO_Application_Packs_v2.6.6.json','dist\extensions\TACTEVIO_Blender_Addon_v0.2.0.zip','dist\extensions\TACTEVIO_Figma_DevPlugin_v0.2.0.zip','dist\extensions\TACTEVIO_Photoshop_UXP_DevPlugin_v0.2.0.zip','dist\extensions\TACTEVIO_SCS_Telemetry_x64.dll','dist\extensions\TACTEVIO_VSCode_v0.2.0.vsix')
    foreach($n in $managed){
        $f=Join-Path $dest $n;if(Test-Path -LiteralPath $f -PathType Leaf){Remove-Item -LiteralPath $f -Force}
    }
    foreach($dir in @('Android','Documentation','dist\extensions','dist')){
        $f=Join-Path $dest $dir;if((Test-Path -LiteralPath $f -PathType Container) -and !(Get-ChildItem -LiteralPath $f -Force | Select-Object -First 1)){Remove-Item -LiteralPath $f}
    }
    $ws=New-Object -ComObject WScript.Shell
    foreach($link in @((Join-Path ([Environment]::GetFolderPath('Programs')) ($title+'.lnk')),(Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($title+'.lnk')),(Join-Path ([Environment]::GetFolderPath('Programs')) 'TACTEVIO.lnk'))){
        if((Test-Path -LiteralPath $link) -and $ws.CreateShortcut($link).TargetPath -ieq $exe){Remove-Item -LiteralPath $link -Force}
    }
    $startup=Join-Path ([Environment]::GetFolderPath('Startup')) 'StreamDesk.cmd'
    if((Test-Path -LiteralPath $startup -PathType Leaf) -and (Get-Content -LiteralPath $startup -Raw).Contains('"'+$exe+'"')){Remove-Item -LiteralPath $startup -Force}
    if(Test-Path $arp){$entry=Get-ItemProperty $arp;if($entry.InstallLocation -ieq $dest){Remove-Item $arp -Force}}
    $self=Join-Path $dest 'Uninstall_PC.ps1';if(Test-Path -LiteralPath $self -PathType Leaf){Remove-Item -LiteralPath $self -Force}
    if($Interactive){[void][Windows.Forms.MessageBox]::Show('Uninstallation complete. All user data retained.','TACTEVIO',[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Information)}
    Write-Output 'Executable and registration removed; all user data retained.'
}catch{
    if($Interactive){[void][Windows.Forms.MessageBox]::Show($_.Exception.Message,'Uninstall failed',[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Error)}
    Write-Error $_;exit 1
}
