#include <windows.h>
static WCHAR path[32768],cmd[32768];
static STARTUPINFOW si;
static PROCESS_INFORMATION pi;
void mainCRTStartup(void){
 DWORD n=GetModuleFileNameW(NULL,path,32500);
 if(!n||n>=32500) ExitProcess(1);
 while(n && path[n-1]!=L'\\') path[--n]=0;
 if(!SetCurrentDirectoryW(path)) ExitProcess(1);
 lstrcatW(path,L"runtime\\pythonw.exe");
 lstrcpyW(cmd,L"\"");
 lstrcatW(cmd,path);
 lstrcatW(cmd,L"\" portable.py");
 si.cb=sizeof(si);
 if(!CreateProcessW(path,cmd,NULL,NULL,FALSE,0,NULL,NULL,&si,&pi)) {
 MessageBoxW(NULL,L"Extract the entire Finch folder before starting.",L"Finch",0);
 ExitProcess(1);
 }
 ExitProcess(0);
}
