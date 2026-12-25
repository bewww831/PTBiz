Unicode True
Name "PTBiz"
OutFile "C:\Users\kjira\Projects\PTBiz\desktop\installer\PTBiz-Setup-1.0.1-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\PTBiz"
RequestExecutionLevel user
SetCompressor /SOLID lzma

Icon "C:\Users\kjira\Projects\PTBiz\desktop\dist\PTBiz-1.0.1-win-x64\ptbiz.ico"
UninstallIcon "C:\Users\kjira\Projects\PTBiz\desktop\dist\PTBiz-1.0.1-win-x64\ptbiz.ico"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Install PTBiz"
    SetShellVarContext current
    SetOutPath "$INSTDIR"

    File /r /x server.staging.json /x server.json "C:\Users\kjira\Projects\PTBiz\desktop\dist\PTBiz-1.0.1-win-x64\*"

    SetOverwrite off
    File "C:\Users\kjira\Projects\PTBiz\desktop\dist\PTBiz-1.0.1-win-x64\server.json"
    SetOverwrite on

    CreateShortcut "$DESKTOP\PTBiz.lnk" "$INSTDIR\PTBiz.exe"
    CreateDirectory "$SMPROGRAMS\PTBiz"
    CreateShortcut "$SMPROGRAMS\PTBiz\PTBiz.lnk" "$INSTDIR\PTBiz.exe"

    WriteUninstaller "$INSTDIR\Uninstall.exe"

    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz" "DisplayName" "PTBiz"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz" "DisplayVersion" "1.0.1"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz" "Publisher" "P.T. Plastic"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz" "DisplayIcon" "$INSTDIR\ptbiz.ico"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    Delete "$DESKTOP\PTBiz.lnk"
    Delete "$SMPROGRAMS\PTBiz\PTBiz.lnk"
    RMDir "$SMPROGRAMS\PTBiz"
    DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PTBiz"

    RMDir /r "$LOCALAPPDATA\Programs\PTBiz"
SectionEnd
