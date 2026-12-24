Unicode true
!include "FileFunc.nsh"
!ifndef FINCH_PAYLOAD
  !define FINCH_PAYLOAD "dist\windows"
!endif
!ifndef FINCH_OUTPUT
  !define FINCH_OUTPUT "Finch-Setup.exe"
!endif
; Only the extraction stub is x86. The Finch payload runs natively as x64.
Target x86-unicode
Name "Finch"
OutFile "${FINCH_OUTPUT}"
Icon "Finch.ico"
RequestExecutionLevel user
SetCompressor zlib
ShowInstDetails nevershow
Page instfiles
AutoCloseWindow true
Section
  InitPluginsDir
  SetOutPath "$PLUGINSDIR\Finch"
  File /r "${FINCH_PAYLOAD}\*"
  HideWindow
  ${GetParameters} $1
  StrCmpS $1 "--check-playback" diagnostic
  StrCmpS $1 "--self-test" diagnostic
  ClearErrors
  ExecWait '"$PLUGINSDIR\Finch\Finch.exe" --bundle "$EXEDIR\."' $0
  IfErrors failed
  StrCmp $0 0 done
  failed:
  SetErrorLevel 1
  MessageBox MB_ICONSTOP "Finch could not start or closed unexpectedly."
  Goto done
  diagnostic:
  ClearErrors
  ExecWait '"$PLUGINSDIR\Finch\Finch.exe" $1' $0
  IfErrors failed
  SetErrorLevel $0
  done:
SectionEnd
