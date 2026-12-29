!include "Win\RestartManager.nsh"

# Agent hooks and the status line run server\dashhub-server.exe outside the app, so its files stay locked during an update.
# The Restart Manager asks the processes using these files to close, as Windows Installer does. A taskkill by name looks like malware to antivirus engines.
!macro DASHHUB_FREE_SERVER
  Push $0
  Push $1
  !insertmacro RestartManager_StartSession $1
  ${If} $1 != ""
    !insertmacro RestartManager_RegisterFile $1 "$INSTDIR\${MAINBINARYNAME}.exe"
    !insertmacro RestartManager_RegisterFile $1 "$INSTDIR\server\dashhub-server.exe"
    !insertmacro RestartManager_Shutdown $1
    !insertmacro RestartManager_EndSession $1
  ${EndIf}
  RMDir /r "$INSTDIR\server.old"
  # A closing process or an antivirus scan can hold a file for a moment longer, so the rename is retried for up to 10 seconds.
  StrCpy $1 0
  ${DoWhile} ${FileExists} "$INSTDIR\server\*.*"
    ClearErrors
    Rename "$INSTDIR\server" "$INSTDIR\server.old"
    ${IfNotThen} ${Errors} ${|} ${Break} ${|}
    IntOp $1 $1 + 1
    ${IfThen} $1 >= 40 ${|} ${Break} ${|}
    Sleep 250
  ${Loop}
  RMDir /r "$INSTDIR\server.old"
  Pop $1
  Pop $0
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro DASHHUB_FREE_SERVER
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro DASHHUB_FREE_SERVER
  Push $0
  nsExec::Exec 'schtasks /Delete /TN DashHub /F'
  Pop $0
  Pop $0
!macroend
