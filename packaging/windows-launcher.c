#define _WIN32_WINNT 0x0602
#include <windows.h>
#include <shellapi.h>

typedef int (__cdecl *PythonMain)(int, wchar_t **);
static WCHAR runtime[32768];

void mainCRTStartup(void) {
    DWORD n = GetModuleFileNameW(NULL, runtime, 32500);
    if (!n || n >= 32500) ExitProcess(1);
    while (n && runtime[n-1] != L'\\') runtime[--n] = 0;
    if (!n || !SetCurrentDirectoryW(runtime)) ExitProcess(1);
    lstrcatW(runtime, L"runtime");
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS) ||
        !AddDllDirectory(runtime)) ExitProcess(1);
    lstrcatW(runtime, L"\\python312.dll");
    HMODULE dll = LoadLibraryExW(runtime, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    PythonMain run = dll ? (PythonMain)GetProcAddress(dll, "Py_Main") : NULL;
    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!run || !argv) {
        MessageBoxW(NULL, L"Finch could not load its runtime.", L"Finch", MB_ICONERROR);
        ExitProcess(1);
    }
    // Only accept the portable data location, never arbitrary interpreter flags.
    LPWSTR args[] = {argv[0], L"-I", L"-B", L"portable.py", NULL, NULL, NULL};
    if (argc == 3 && !lstrcmpW(argv[1], L"--bundle")) {
        args[4] = argv[1];
        args[5] = argv[2];
    }
    ExitProcess(run(args[4] ? 6 : 4, args));
}
