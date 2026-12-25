#include <windows.h>
#include <mutex>
#include <map>
#include <set>
#include "include/cef_v8.h"
#include <sstream>
#include <functional>
#include <string>
#include "include/cef_app.h"
#include "include/cef_sandbox_win.h"
#include "include/cef_version_info.h"
#include "include/cef_parser.h"
#include "include/cef_devtools_message_observer.h"

// Only the browser process talks to the local Rules instance. No HTTP bridge,
// debugging port, request bodies, headers or page-accessible JavaScript bindings.
namespace {
constexpr char kLive[] = "https://www.twitch.tv/directory/all";
std::mutex channel;
bool Transfer(HANDLE pipe, char* data, DWORD left, bool send) {
  while (left) {
    DWORD n = 0;
    BOOL ok = send ? WriteFile(pipe, data, left, &n, nullptr)
                   : ReadFile(pipe, data, left, &n, nullptr);
    if (!ok || !n) return false;
    data += n;
    left -= n;
  }
  return true;
}

std::string Ask(std::string msg) {
  std::lock_guard<std::mutex> guard(channel);
  HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE), in = GetStdHandle(STD_INPUT_HANDLE);
  if (msg.size() > 4194304) return {};
  DWORD n = static_cast<DWORD>(msg.size());
  auto size = reinterpret_cast<char*>(&n);
  if (!Transfer(out, size, 4, true) || !Transfer(out, msg.data(), n, true) ||
      !Transfer(in, size, 4, false) || n > 4194304) return {};
  std::string result(n, 0);
  return Transfer(in, result.data(), n, false) ? result : "";
}

class Finch : public CefClient, public CefLifeSpanHandler,
                    public CefRequestHandler, public CefRequestContextHandler,
                    public CefResourceRequestHandler, public CefDisplayHandler,
                    public CefDownloadHandler, public CefLoadHandler, public CefPermissionHandler, public CefKeyboardHandler, public CefContextMenuHandler {
 public:
  Finch(bool offline, bool live) : offline_(offline), live_(live) {}
  CefRefPtr<CefLifeSpanHandler> GetLifeSpanHandler() override { return this; }
  CefRefPtr<CefDisplayHandler> GetDisplayHandler() override { return this; }
  CefRefPtr<CefRequestHandler> GetRequestHandler() override { return this; }
  CefRefPtr<CefDownloadHandler> GetDownloadHandler() override { return this; }
  CefRefPtr<CefLoadHandler> GetLoadHandler() override { return this; }
  CefRefPtr<CefPermissionHandler> GetPermissionHandler() override { return this; }
  bool OnRequestMediaAccessPermission(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>,
      const CefString&, uint32_t, CefRefPtr<CefMediaAccessCallback> callback) override {
    callback->Cancel();
    return true;
  }
  bool OnShowPermissionPrompt(CefRefPtr<CefBrowser>, uint64_t, const CefString&,
      uint32_t, CefRefPtr<CefPermissionPromptCallback> callback) override {
    callback->Continue(CEF_PERMISSION_RESULT_DENY);
    return true;
  }
  bool OnOpenURLFromTab(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>, const CefString&,
      CefRequestHandler::WindowOpenDisposition, bool) override { return true; }
  bool CanDownload(CefRefPtr<CefBrowser>, const CefString&, const CefString&) override {
    return false;
  }
  bool OnBeforePopup(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>, int,
                     const CefString&, const CefString&, CefLifeSpanHandler::WindowOpenDisposition,
                     bool, const CefPopupFeatures&, CefWindowInfo&,
                     CefRefPtr<CefClient>&, CefBrowserSettings&,
                     CefRefPtr<CefDictionaryValue>&, bool*) override { return true; }
  bool OnBeforeBrowse(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame> frame,
                      CefRefPtr<CefRequest> request, bool, bool) override {
    if (!frame->IsMain()) return false;
    auto url = request->GetURL().ToString();
    if (offline_) return !url.starts_with("data:text/html;base64,");
    return !url.starts_with("https://www.twitch.tv/");
  }
  CefRefPtr<CefResourceRequestHandler> GetResourceRequestHandler(
      CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>, CefRefPtr<CefRequest>, bool,
      bool, const CefString&, bool&) override { return this; }
  cef_return_value_t OnBeforeResourceLoad(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>,
      CefRefPtr<CefRequest> request, CefRefPtr<CefCallback>) override {
    const auto url = request->GetURL().ToString();
    if (url.starts_with("blob:") || url.starts_with("data:")) return RV_CONTINUE;
    if (offline_ || !url.starts_with("https://")) return RV_CANCEL;
    auto message = "filter " + std::to_string(request->GetResourceType()) + " " + url;
    return Ask(message) == "allow" ? RV_CONTINUE : RV_CANCEL;
  }
  bool OnResourceResponse(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame>,
      CefRefPtr<CefRequest> request, CefRefPtr<CefResponse> response) override {
    if (live_ && response->GetStatus() == 200) {
      auto mime = response->GetMimeType().ToString();
      if (mime == "application/vnd.apple.mpegurl" || mime == "application/x-mpegurl")
        Ask("playlist");
      if (mime == "video/mp2t" || mime == "video/mp4") Ask("segment");
    }
    if (!live_ && request->GetURL().ToString().starts_with("https://passport.twitch.tv/"))
      Ask("status " + std::to_string(response->GetStatus()));
    return false;
  }
  void OnLoadEnd(CefRefPtr<CefBrowser>, CefRefPtr<CefFrame> frame, int) override {
    if (!offline_ && frame->IsMain() &&
        frame->GetURL().ToString().starts_with("https://www.twitch.tv/")) {
      const auto code = Ask("cosmetics");
      if (!code.empty()) frame->ExecuteJavaScript(code, "", 0);
      Ask("loaded");
      if (live_ && !frame->GetURL().ToString().starts_with("https://www.twitch.tv/login"))
        frame->ExecuteJavaScript(Ask("probe"), "", 0);
    }
  }
  void OnTitleChange(CefRefPtr<CefBrowser> browser, const CefString& title) override {
    if (live_) {
      const auto message = title.ToString();
      if (message.starts_with("FinchLive:") && message.size() < 128 &&
          message.find_first_not_of("0123456789,", 10) == std::string::npos &&
          Ask(message) == "done") browser->GetHost()->CloseBrowser(true);
      return;
    }
    if (!offline_) return;
    auto value = title.ToString();
    if (value.starts_with("FinchResult:") && value.size() < 256) {
      Ask(value);
      browser->GetHost()->CloseBrowser(true);
    }
  }
  void OnBeforeClose(CefRefPtr<CefBrowser>) override { CefQuitMessageLoop(); }
 private:
  const bool offline_;
  const bool live_;
  IMPLEMENT_REFCOUNTING(Finch);
};

#include "desktop.inc"
#include "click_guard.inc"

class App final : public CefApp, public CefBrowserProcessHandler {
 public:
  CefRefPtr<CefBrowserProcessHandler> GetBrowserProcessHandler() override {return this;}
  void OnContextInitialized() override {
    auto url = Ask("start");
    if (url == "desktop" || url == "vault") {
      CefRefPtr<Desktop> desktop(new Desktop(url == "vault"));
      desktop->Start();
      return;
    }
    bool offline = url.starts_with("data:text/html;base64,");
    if (!offline && url != kLive && url != "https://www.twitch.tv/login") {
      CefQuitMessageLoop();
      return;
    }
    CefRefPtr<Finch> client(new Finch(offline, url == kLive));
    CefRequestContextSettings options;
    auto ctx = CefRequestContext::CreateContext(options, client);
    if (!ctx || !ctx->GetCachePath().empty() || Ask("private") != "ready") {
      CefQuitMessageLoop();
      return;
    }
    CefWindowInfo win;
    win.SetAsPopup(nullptr, offline ? "Finch CEF - Local playback" :
                                    "Finch CEF - Private test - https://www.twitch.tv");
    win.runtime_style = CEF_RUNTIME_STYLE_ALLOY;
    win.bounds = CefRect(80, 80, 1100, 760);
    CefBrowserSettings settings;
    if (!CefBrowserHost::CreateBrowser(win, client, url, settings, nullptr, ctx))
      CefQuitMessageLoop();
  }
 private:
  IMPLEMENT_REFCOUNTING(App);
};
}

CEF_BOOTSTRAP_EXPORT int RunWinMain(HINSTANCE instance, LPWSTR, int,
                                    void* sandbox, cef_version_info_t*) {
  if (!sandbox) return 10;
  CefMainArgs args(instance);
  int rc = CefExecuteProcess(args, new DesktopRenderer, sandbox);
  if (rc >= 0) return rc;
  if (GetFileType(GetStdHandle(STD_INPUT_HANDLE)) != FILE_TYPE_PIPE ||
      GetFileType(GetStdHandle(STD_OUTPUT_HANDLE)) != FILE_TYPE_PIPE) return 11;
  CefSettings settings;
  settings.command_line_args_disabled = true;
  settings.log_severity = LOGSEVERITY_DISABLE;
  const auto root = Ask("root");
  if (root.empty()) return 12;
  CefString(&settings.root_cache_path) = root;
  if (!CefInitialize(args, settings, new App, sandbox)) return 13;
  CefRunMessageLoop();
  CefShutdown();
  return 0;
}
