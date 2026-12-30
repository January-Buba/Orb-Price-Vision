// Run the bundled CPython in this process, keeping the correct tray/startup path.
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <wchar.h>
#include <stdlib.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, PWSTR cmd, int show) {
    static wchar_t dll[32768];
    const wchar_t suffix[] = L"runtime\\python312.dll";
    DWORD size = GetModuleFileNameW(NULL, dll, 32768);
    if (!size || size + _countof(suffix) >= 32768) return 1;
    wcscpy(wcsrchr(dll, L'\\') + 1, suffix);
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    HMODULE python = LoadLibraryExW(dll, NULL,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    typedef int (*Entry)(int, wchar_t **);
    Entry run = python ? (Entry)GetProcAddress(python, "Py_Main") : NULL;
    if (!run) {
        MessageBoxW(NULL, L"Cannot load runtime. Extract all files or reinstall.",
                    L"Orb Price Vision", MB_ICONERROR);
        return 1;
    }
    wchar_t **args = calloc(__argc + 5, sizeof(*args));
    if (!args) return 1;
    args[0] = __wargv[0];
    args[1] = L"-I";
    args[2] = L"-B";
    args[3] = L"-m";
    args[4] = L"orb_start";
    for (int i = 1; i < __argc; i++) args[i+4] = __wargv[i];
    int result = run(__argc+4, args);
    if (result && !wcsstr(cmd, L"--smoke"))
        MessageBoxW(NULL, L"Startup failed. Check vision.log in LocalAppData\\OrbPriceVision.",
                    L"Orb Price Vision", MB_ICONERROR);
    return result;
}
