Unicode true
Target amd64-unicode
Name "Finch"
OutFile "Finch-Setup.exe"
Icon "Finch.ico"
RequestExecutionLevel user
SetCompressor zlib
ShowInstDetails nevershow
Page instfiles
AutoCloseWindow true
Section
  InitPluginsDir
  SetOutPath "$PLUGINSDIR\Finch"
  File /r "dist/windows/*"
  HideWindow
  ClearErrors
  ExecWait '"$PLUGINSDIR\Finch\runtime\pythonw.exe" -I -B portable.py --bundle "$EXEDIR\."' $0
  IfErrors failed
  StrCmp $0 0 done
  failed:
  MessageBox MB_ICONSTOP "Finch could not start or closed unexpectedly."
  done:
SectionEnd
