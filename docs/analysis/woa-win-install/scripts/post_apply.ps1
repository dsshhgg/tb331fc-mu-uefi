# post-apply configuration for an offline applied Windows 11 ARM64 image.
# Run after:  dism /Apply-Image /ImageFile:<wim> /Index:1 /ApplyDir:W:\
# W: is the NTFS volume inside the fixed VHD (1 MiB aligned offset).
$ErrorActionPreference = 'Stop'
$Vol  = 'W:\'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path

# 1) answer file for the first boot (specialize + skip OOBE + autologon)
$panther = $Vol + 'Windows\Panther'
New-Item -ItemType Directory -Force $panther | Out-Null
Copy-Item (Join-Path $Here 'unattend.xml') (Join-Path $panther 'unattend.xml') -Force
"unattend.xml placed: " + ((Get-Item (Join-Path $panther 'unattend.xml')).Length) + " B"

# 2) offline SYSTEM hive
$sys = $Vol + 'Windows\System32\config\SYSTEM'
reg unload HKLM\OFFSYS 2>$null | Out-Null
reg load HKLM\OFFSYS $sys | Out-Null
# small fixed pagefile: a 20 GiB volume must still hold pagefile + temp files
reg add 'HKLM\OFFSYS\ControlSet001\Control\Session Manager\Memory Management' /v PagingFiles /t REG_MULTI_SZ /d 'C:\pagefile.sys 2048 4096' /f | Out-Null
# no hibernation (hiberfil.sys would need ~40% of RAM), no fast startup
reg add 'HKLM\OFFSYS\ControlSet001\Control\Power' /v HibernateEnabled /t REG_DWORD /d 0 /f | Out-Null
reg add 'HKLM\OFFSYS\ControlSet001\Control\Session Manager\Power' /v HiberbootEnabled /t REG_DWORD /d 0 /f | Out-Null
reg unload HKLM\OFFSYS | Out-Null

# 3) offline SOFTWARE hive: keep OOBE from demanding a network account
$sw = $Vol + 'Windows\System32\config\SOFTWARE'
reg unload HKLM\OFFSW 2>$null | Out-Null
reg load HKLM\OFFSW $sw | Out-Null
reg add 'HKLM\OFFSW\Microsoft\Windows\CurrentVersion\OOBE' /v BypassNRO /t REG_DWORD /d 1 /f | Out-Null
reg unload HKLM\OFFSW | Out-Null

# 4) sanity check
foreach ($f in @('Windows\System32\winload.efi','Windows\System32\winload.exe',
                 'Windows\System32\ntoskrnl.exe','Windows\System32\config\SYSTEM',
                 'Windows\Boot\EFI\bootmgfw.efi')) {
  $p = Join-Path $Vol $f
  if (Test-Path $p) { "OK   {0}  {1:N0} B" -f $f, ((Get-Item $p).Length) } else { "MISS $f" }
}
