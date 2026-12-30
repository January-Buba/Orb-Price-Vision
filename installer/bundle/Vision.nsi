Target amd64-unicode
Unicode true
RequestExecutionLevel user
Name "Orb Price Vision"
Icon "vision.ico"
UninstallIcon "vision.ico"
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "LogicLib.nsh"
!define APPKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\OrbPriceVisionFolder"
!define RUNKEY "Software\Microsoft\Windows\CurrentVersion\Run"
!ifdef GENERATOR
OutFile "MakeRemoval.exe"
SilentInstall silent
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!else
OutFile "OrbPriceVision-Setup-win-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\OrbPriceVisionFolder"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!endif
!insertmacro MUI_LANGUAGE "Russian"
!insertmacro MUI_LANGUAGE "English"
!ifdef GENERATOR
Section
 WriteUninstaller "$EXEDIR\Remove-OrbPriceVision.exe"
SectionEnd
Function un.onInit
 SetRegView 64
 IfFileExists "$INSTDIR\OrbPriceVision.exe" +2 0
 Abort
FunctionEnd
Section "Uninstall"
 !include "check.nsh"
 ClearErrors
 Delete "$INSTDIR\OrbPriceVision.exe"
 IfErrors busy
 !include "delete.nsh"
 ReadRegStr $0 HKCU "${RUNKEY}" "OrbPriceVision"
 StrCmp $0 '"$INSTDIR\OrbPriceVision.exe"' 0 +2
 DeleteRegValue HKCU "${RUNKEY}" "OrbPriceVision"
 ReadRegStr $0 HKCU "${APPKEY}" "InstallLocation"
 StrCmp $0 "$INSTDIR" 0 portable
 Delete "$SMPROGRAMS\Orb Price Vision (x64).lnk"
 DeleteRegKey HKCU "${APPKEY}"
 portable:
 Delete "$INSTDIR\Remove-OrbPriceVision.exe"
 RMDir "$INSTDIR"
 Goto done
 busy:
 MessageBox MB_ICONSTOP "Закройте Orb Price Vision и повторите удаление. / Close the app and retry." /SD IDOK
 Abort
 done:
SectionEnd
!else
Section
 SetRegView 64
 ReadRegStr $0 HKCU "${APPKEY}" "InstallLocation"
 StrCmp $0 "" fresh
 IfFileExists "$0\OrbPriceVision.exe" conflict
 fresh:
 IfFileExists "$INSTDIR\*.*" conflict
 SetOutPath "$INSTDIR"
 File /r "payload\*"
 CreateShortcut "$SMPROGRAMS\Orb Price Vision (x64).lnk" "$INSTDIR\OrbPriceVision.exe"
 WriteRegStr HKCU "${APPKEY}" "DisplayName" "Orb Price Vision (x64)"
 WriteRegStr HKCU "${APPKEY}" "DisplayIcon" "$INSTDIR\OrbPriceVision.exe"
 WriteRegStr HKCU "${APPKEY}" "InstallLocation" "$INSTDIR"
 WriteRegStr HKCU "${APPKEY}" "UninstallString" '"$INSTDIR\Remove-OrbPriceVision.exe"'
 WriteRegDWORD HKCU "${APPKEY}" "NoModify" 1
 WriteRegDWORD HKCU "${APPKEY}" "NoRepair" 1
 Goto done
 conflict:
 MessageBox MB_ICONSTOP "Удалите предыдущую сборку x64 и выберите новую папку. / Remove any previous x64 build and choose a new folder." /SD IDOK
 Abort
 done:
SectionEnd
!endif
