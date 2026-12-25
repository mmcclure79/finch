// Native child windows. Only trusted code on the private pipe issues commands.
// Renderer-controlled strings always travel as payloads, never as commands.
bool Allowed(const std::string& url, bool vault) {
  CefURLParts parts;
  if (!CefParseURL(url, parts) || parts.username.length || parts.password.length ||
      !parts.host.length) return false;
  auto scheme = CefString(&parts.scheme).ToString();
  if (!vault) return scheme == "https" || scheme == "http";
  return scheme == "https" && CefString(&parts.host) == "vault.bitwarden.com" &&
         (!parts.port.length || CefString(&parts.port) == "443");
}

using BrowserRef = CefRefPtr<CefBrowser>;
using FrameRef = CefRefPtr<CefFrame>;
using RequestRef = CefRefPtr<CefRequest>;

// Parent and child HWNDs can synchronously send each other Win32 messages.
// Keep the CEF UI thread free while the policy process handles pipe traffic.
class Work final : public CefTask {
 public:
  explicit Work(std::function<void()> fn) : fn_(fn) {}
  void Execute() override { fn_(); }
 private:
  std::function<void()> fn_;
  IMPLEMENT_REFCOUNTING(Work);
};

void Notify(std::string message) {
  CefPostTask(TID_FILE_USER_BLOCKING, new Work([message] { Ask(message); }));
}

// A document-bound function handle in an isolated main-frame world. Only
// the native Login action can supply arguments. Never interpolate credentials.
class FieldCheck final : public CefDevToolsMessageObserver {
 public:
  FieldCheck(std::string reply, std::string url)
      : reply_(reply), url_(url) {}
  void Start(BrowserRef b) {
    registration_ = b->GetHost()->AddDevToolsMessageObserver(this);
    Send(b, "Page.getFrameTree", CefDictionaryValue::Create());
  }
  void Cancel() {
    registration_ = nullptr;
    if (host_ && !object_.empty()) {
      auto args = CefDictionaryValue::Create();
      args->SetString("objectId", object_);
      host_->ExecuteDevToolsMethod(0, "Runtime.releaseObject", args);
    }
    object_.clear();
    host_ = nullptr;
  }
  void Fill(BrowserRef b, const std::string& token, const std::string& data) {
    if (!registration_ || stage_ != 4 || object_.empty() ||
        !reply_.ends_with(" " + token) || b->IsLoading() ||
        b->GetMainFrame()->GetURL().ToString() != url_) return;
    auto value = CefParseJSON(data, JSON_PARSER_RFC);
    if (!value || value->GetType() != VTYPE_LIST || value->GetList()->GetSize() != 3) return;
    auto params = CefListValue::Create();
    for (size_t i = 0; i != 3; ++i) {
      if (value->GetList()->GetType(i) != VTYPE_STRING) return;
      auto arg = CefDictionaryValue::Create();
      arg->SetString("value", value->GetList()->GetString(i));
      params->SetDictionary(i, arg);
    }
    auto args = CefDictionaryValue::Create();
    args->SetString("objectId", object_);
    args->SetString("functionDeclaration", "function(o,u,p){return this(o,u,p)}");
    args->SetList("arguments", params);
    args->SetBool("returnByValue", true);
    args->SetBool("silent", true);
    if (auto pos = reply_.find(" field "); pos != std::string::npos)
      reply_.replace(pos, 7, " filled ");
    Send(b, "Runtime.callFunctionOn", args);
  }
  void OnDevToolsMethodResult(BrowserRef b, int id, bool success,
                              const void* data, size_t size) override {
    if (id != pending_ || !registration_) return;
    if (!success || b->IsLoading() || b->GetMainFrame()->GetURL().ToString() != url_)
      return Finish(false);
    auto value = CefParseJSON(data, size, JSON_PARSER_RFC);
    if (!value || value->GetType() != VTYPE_DICTIONARY) return Finish(false);
    auto result = value->GetDictionary();
    auto args = CefDictionaryValue::Create();
    if (stage_ == 1) {
      auto tree = result->GetDictionary("frameTree");
      auto frame = tree ? tree->GetDictionary("frame") : nullptr;
      if (!frame || frame->GetString("id").empty()) return Finish(false);
      args->SetString("frameId", frame->GetString("id"));
      args->SetString("worldName", "FinchFieldCheck");
      Send(b, "Page.createIsolatedWorld", args);
    } else if (stage_ == 2) {
      int context = result->GetInt("executionContextId");
      if (context <= 0) return Finish(false);
      args->SetInt("contextId", context);
      args->SetBool("silent", true);
      args->SetString("expression", R"JS(
        (() => {
          if (!isSecureContext || location.protocol !== 'https:' || self !== top) return false;
          const href = location.href;
          const visible = e => {
            const r = e.getBoundingClientRect();
            return e.isConnected && !e.matches(':disabled,[readonly]') &&
              e.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
              r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 &&
              r.left < innerWidth && r.top < innerHeight;
          };
          function safeForm(f, fields) {
            if (!f) return true;
            if (new URL(f.action).origin !== location.origin ||
                [...f.elements].some(e => e.hasAttribute('formaction') ||
                  e.hasAttribute('formmethod')) || f.querySelector('[formaction],[formmethod]'))
              return false;
            if (f.method === 'post') return true;
            // Script-driven forms can default to GET. Only unnamed controls
            // are excluded from native form serialization.
            return f.method === 'get' && !f.hasAttribute('action') && !f.hasAttribute('method') &&
              fields.every(e => !e.name && !e.hasAttribute('dirname'));
          }
          function fields() {
            const inputs = [...document.querySelectorAll('input')];
            const passwords = inputs.filter(e => e.type === 'password' && visible(e));
            if (!passwords.length) {
              const ids = inputs.filter(e => visible(e) && ['email','text','tel'].includes(e.type)
                && (/\busername\b/i.test(e.autocomplete) ||
                    (e.type === 'text' && e.name === 'email' && e.form?.method === 'post' &&
                     (e.autocomplete === 'webauthn' || /^ap_email(?:_login)?$/.test(e.id))) ||
                    (e.type === 'email' && /^(email|identifier|login|username)$/i.test(e.name))));
              if (ids.length !== 1) return null;
              const u = ids[0], f = u.form;
              if (/one-time-code/i.test(u.autocomplete) ||
                  !safeForm(f, [u])) return null;
              return [null,u,f];
            }
            if (passwords.length !== 1) return null;
            const p = passwords[0], f = p.form;
            if (/new-password|one-time-code/i.test(p.autocomplete)) return null;
            const possible = inputs.filter(e => e.form === f && visible(e) &&
              ['text','email','tel'].includes(e.type) &&
              !/one-time-code|new-password/i.test(e.autocomplete) &&
              (e.compareDocumentPosition(p) & Node.DOCUMENT_POSITION_FOLLOWING));
            const named = possible.filter(e => /username|email/i.test(e.autocomplete));
            const users = named.length ? named : possible;
            if (users.length > 1 || !safeForm(f, [p,...users])) return null;
            return [p,users[0],f];
          }
          let original = fields(), automatic = false;
          if (!original) return false;
          let used = false;
          const unobscured = el => {
            const r = el.getBoundingClientRect();
            return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2) === el;
          };
          function follow(u, user) {
            const f = u.form;
            if (!f) return Promise.resolve(false);
            const dialog = u.closest('dialog,[role=dialog],[aria-modal=true]');
            const start = performance.now();
            return new Promise(resolve => {
              let clicked = 0;
              const stop = ok => {
                document.removeEventListener('click', click, true);
                document.removeEventListener('input', edit, true);
                document.removeEventListener('visibilitychange', hide);
                clearInterval(timer);
                resolve(ok);
              };
              const hide = () => { if (document.hidden) stop(false); };
              const edit = e => { if (e.target === u && u.value !== user) stop(false); };
              const click = e => {
                if (!e.isTrusted) return;
                const b = e.target.closest?.('button,input[type=submit]');
                if (!b || b.form !== f || !visible(b) || !visible(u) || u.value !== user ||
                    !safeForm(f,[u]) || location.href !== href || !document.hasFocus() ||
                    !/^(continue|weiter|continuer|continua|continuar|doorgaan|kontynuuj|forts\u00e4tt|devam et|\u7d9a\u884c|\u6b21\u306b\u9032\u3080|\u0645\u062a\u0627\u0628\u0639\u0629|\u091c\u093e\u0930\u0940 \u0930\u0916\u0947\u0902)$/iu.test((b.tagName==='INPUT'?b.value:b.innerText).trim()) ||
                    fields()?.[1] !== u || clicked) return stop(false);
                clicked = performance.now();
              };
              const timer = setInterval(() => {
                const now = performance.now();
                if (location.href !== href || document.hidden || now-start>60000 ||
                    (clicked && now-clicked>10000)) return stop(false);
                if (!clicked) return;
                const next = fields();
                if (!next?.[0]) return;
                const [p,other] = next;
                if (dialog && p.closest('dialog,[role=dialog],[aria-modal=true]') !== dialog)
                  return stop(false);
                if (other || p.value || !document.hasFocus() || !unobscured(p) ||
                    (!/\bcurrent-password\b/i.test(p.autocomplete) && p.id !== 'login-password') ||
                    (u.isConnected && u.value !== user)) return stop(false);
                original = next;
                automatic = true;
                used = false;
                stop(true);
              },150);
              document.addEventListener('click',click,true);
              document.addEventListener('input',edit,true);
              document.addEventListener('visibilitychange',hide);
            });
          }
          const fill = (origin,user,secret) => {
            if (used || Boolean(secret) !== Boolean(original[0]) || origin !== location.origin || location.href !== href ||
                document.visibilityState !== 'visible') return false;
            used = true;
            const current = fields();
            if (!current || !current.every((e,i)=>e===original[i])) return false;
            const [p,u] = current;
            if (automatic && (!p || !document.hasFocus() || !unobscured(p))) return false;
            if ((p && p.value) || (u && u.value && u.value !== user) ||
                (u && !user) || (!u && /current-password/i.test(p.autocomplete) === false && !p.form))
              return false;
            const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
            if (u) set.call(u,user);
            if (p) set.call(p,secret);
            for (const el of [u,p]) if (el) {
              el.dispatchEvent(new Event('input',{bubbles:true}));
              el.dispatchEvent(new Event('change',{bubbles:true}));
            }
            if (!p) fill.wait = follow(u,user);
            return true;
          };
          fill.kind = !original[0] ? 'username' : original[1] ? 'both' : 'password';
          return fill;
        })()
      )JS");
      Send(b, "Runtime.evaluate", args);
    } else {
      auto r = result->GetDictionary("result");
      if (stage_ == 3 && r && r->GetString("type") == "function" &&
          !r->GetString("objectId").empty()) {
        object_ = r->GetString("objectId");
        host_ = b->GetHost();
        args->SetString("objectId", object_);
        args->SetString("functionDeclaration", "function(){return this.kind}");
        args->SetBool("returnByValue", true);
        Send(b, "Runtime.callFunctionOn", args);
        return;
      }
      if (stage_ == 4 && r) {
        auto kind = r->GetString("value").ToString();
        if (kind != "username" && kind != "password" && kind != "both") return Finish(false);
        first_ = kind == "username";
        Notify(reply_ + " " + kind);
        return;
      }
      bool ok = r && r->GetType("value") == VTYPE_BOOL && r->GetBool("value");
      if (stage_ == 5 && first_ && ok) {
        first_ = false;
        Notify(reply_ + " yes");
        args->SetString("objectId", object_);
        args->SetString("functionDeclaration", "function(){return this.wait}");
        args->SetBool("awaitPromise", true);
        args->SetBool("returnByValue", true);
        Send(b, "Runtime.callFunctionOn", args);
        return;
      }
      if (stage_ == 6) {
        if (!ok) return Cancel();
        stage_ = 4;
        Notify(reply_ + " continue");
        return;
      }
      Finish(stage_ == 5 && ok);
    }
  }
 private:
  void Send(BrowserRef b, const char* method, CefRefPtr<CefDictionaryValue> args) {
    ++stage_;
    pending_ = b->GetHost()->ExecuteDevToolsMethod(0, method, args);
    if (!pending_) Finish(false);
  }
  void Finish(bool ok) {
    if (stage_ == 6) return Cancel();
    Notify(reply_ + (ok ? " yes" : " no"));
    Cancel();
  }
  bool first_ = false;
  CefString object_;
  CefRefPtr<CefBrowserHost> host_;
  std::string reply_, url_;
  int pending_ = 0, stage_ = 0;
  CefRefPtr<CefRegistration> registration_;
  IMPLEMENT_REFCOUNTING(FieldCheck);
};

class Tab final : public Finch {
 public:
  Tab(int id, bool vault) : Finch(false, false), vault_(vault),
                           prefix_("event " + std::to_string(id) + " ") {}
  BrowserRef browser;
  bool closing = false;
  bool closed = false;
  void Event(const std::string& message) { Notify(prefix_ + message); }
  void CancelCheck() {
    if (check_) check_->Cancel();
    check_ = nullptr;
  }
  void Probe(const std::string& token) {
    CancelCheck();
    auto url = browser->GetMainFrame()->GetURL().ToString();
    if (vault_ || browser->IsLoading() || !url.starts_with("https://") ||
        !Allowed(url, false)) return Event("field " + token + " no");
    check_ = new FieldCheck(prefix_ + "field " + token, url);
    check_->Start(browser);
  }
  void Fill(const std::string& token, const std::string& data) {
    if (!vault_ && check_) check_->Fill(browser, token, data);
  }
  void OnAfterCreated(BrowserRef b) override {
    browser = b;
    if (closing) b->GetHost()->CloseBrowser(true);
    else Event("ready");
  }
  bool DoClose(BrowserRef b) override {
    // The default WM_CLOSE targets the entire Qt window, even for one tab.
    // Tear down only our own child, on its owning thread after this callback.
    CefRefPtr<Tab> self(this);
    CefPostTask(TID_UI, new Work([self, b] {
      if (self->browser && self->browser->IsSame(b)) {
        HWND child = b->GetHost()->GetWindowHandle();
        if (child) DestroyWindow(child);
      }
    }));
    return true;
  }
  void OnBeforeClose(BrowserRef) override {
    CancelCheck();
    browser = nullptr;
    closed = true;
    Event("closed");
  }
  void Close() {
    if (closing) return;
    closing = true;
    CancelCheck();
    if (browser) browser->GetHost()->CloseBrowser(true);
  }
  bool OnProcessMessageReceived(BrowserRef, FrameRef frame, CefProcessId source,
                                CefRefPtr<CefProcessMessage> message) override {
    if (vault_ || closing || source != PID_RENDERER || !frame || !frame->IsValid())
      return false;
    const auto name = message->GetName();
    if (name == "Finch.Field" || name == "Finch.Surface" ||
        name == "Finch.LocalLink" || name == "Finch.Overlay") {
      restriction_ = name == "Finch.Field" ? "fieldblocked" :
                     name == "Finch.Overlay" ? "overlayblocked" :
                     name == "Finch.LocalLink" ? "linkblocked" : "surfaceblocked";
      press_until_ = GetTickCount64() + 1200;
      press_frame_ = frame->GetIdentifier();
      return true;
    }
    if (message->GetName() == "Finch.NextPress") {
      if (press_frame_ == frame->GetIdentifier()) press_until_ = 0;
      return true;
    }
    return false;
  }
  bool RestrictedPress() const { return GetTickCount64() < press_until_; }
  bool SameOrigin(FrameRef frame, const CefString& target) const {
    CefURLParts from, to;
    return frame && CefParseURL(frame->GetURL(), from) && CefParseURL(target, to) &&
           from.origin.length && CefString(&from.origin) == CefString(&to.origin);
  }
  // Always cancel native windows. A trusted click may instead request a
  // filtered Finch tab, without an opener or a page-controlled window.
  bool NewTab(FrameRef frame, const CefString& target, cef_window_open_disposition_t disposition,
              bool gesture) {
    if (vault_ || closing || !gesture) return true;
    if (RestrictedPress() && (restriction_ != "linkblocked" ||
        (frame && frame->GetIdentifier() == press_frame_ && !SameOrigin(frame, target)))) {
      Event(restriction_);
      return true;
    }
    if (disposition != CEF_WOD_NEW_FOREGROUND_TAB &&
        disposition != CEF_WOD_NEW_BACKGROUND_TAB &&
        disposition != CEF_WOD_NEW_WINDOW &&
        disposition != CEF_WOD_NEW_POPUP) return true;
    auto url = target.ToString();
    if (Allowed(url, false))
      Event(std::string(disposition == CEF_WOD_NEW_BACKGROUND_TAB ?
                        "background " : "newtab ") + url);
    return true;
  }
  bool OnBeforePopup(BrowserRef, FrameRef frame, int, const CefString& target,
                     const CefString&, CefLifeSpanHandler::WindowOpenDisposition disposition,
                     bool gesture, const CefPopupFeatures&, CefWindowInfo&,
                     CefRefPtr<CefClient>&, CefBrowserSettings&,
                     CefRefPtr<CefDictionaryValue>&, bool*) override {
    return NewTab(frame, target, disposition, gesture);
  }
  bool OnOpenURLFromTab(BrowserRef, FrameRef frame, const CefString& target,
                        CefRequestHandler::WindowOpenDisposition disposition,
                        bool gesture) override {
    return NewTab(frame, target, disposition, gesture);
  }
  bool OnBeforeBrowse(BrowserRef, FrameRef frame, RequestRef r, bool, bool redirect) override {
    if (!frame->IsMain()) return false;
    if (!Allowed(r->GetURL().ToString(), vault_)) return true;
    // Leave normal link navigation, form submissions and history intact.
    auto transition = r->GetTransitionType();
    if (RestrictedPress() && restriction_ != "linkblocked" && !redirect && (transition & TT_SOURCE_MASK) == TT_LINK &&
        !(transition & (TT_FORWARD_BACK_FLAG | TT_DIRECT_LOAD_FLAG | TT_FROM_API_FLAG))) {
      // Ordinary page surfaces include script-driven same-origin cards.
      if (restriction_ != "surfaceblocked" || !SameOrigin(frame, r->GetURL())) {
        Event(restriction_);
        return true;
      }
    }
    press_until_ = 0;
    CancelCheck();
    Event("loading");
    return false;
  }
  cef_return_value_t OnBeforeResourceLoad(BrowserRef b, FrameRef, RequestRef r,
                                         CefRefPtr<CefCallback>) override {
    auto target = r->GetURL().ToString();
    auto kind = r->GetResourceType();
    bool main = kind == RT_MAIN_FRAME || kind == RT_NAVIGATION_PRELOAD_MAIN_FRAME;
    if (main && !Allowed(target, vault_)) return RV_CANCEL;
    if (!main && (target.starts_with("data:") || target.starts_with("blob:"))) return RV_CONTINUE;
    if (!Allowed(target, false) || (vault_ && !target.starts_with("https://"))) return RV_CANCEL;
    std::string source = r->GetFirstPartyForCookies().ToString();
    if (b && b->GetMainFrame() && !main) source = b->GetMainFrame()->GetURL().ToString();
    if (main || source.empty()) source = target;
    if (vault_) {
      source = "https://vault.bitwarden.com/";
      target = target.substr(0, target.find_first_of("?#"));
    }
    return Ask("request " + std::to_string(kind) + " " + source + "\n" + target) == "allow"
        ? RV_CONTINUE : RV_CANCEL;
  }
  bool OnResourceResponse(BrowserRef, FrameRef, RequestRef, CefRefPtr<CefResponse>) override {
    return false;
  }
  void OnLoadEnd(BrowserRef, FrameRef frame, int status) override {
    if (!frame->IsMain()) return;
    if (!vault_ && Allowed(frame->GetURL().ToString(), false)) {
      auto url = frame->GetURL().ToString();
      CefPostTask(TID_FILE_USER_BLOCKING, new Work([frame, url] {
        auto css = Ask("style " + url);
        CefPostTask(TID_UI, new Work([frame, url, css] {
          if (frame->IsValid() && frame->GetURL().ToString() == url && css.starts_with("(()=>"))
            frame->ExecuteJavaScript(css, "", 0);
        }));
      }));
    }
    Event("loaded " + std::to_string(status));
  }
  void OnAddressChange(BrowserRef, FrameRef frame, const CefString& url) override {
    if (!frame->IsMain()) return;
    CancelCheck();
    if (!vault_) Event("url " + url.ToString());
  }
  void OnTitleChange(BrowserRef, const CefString& title) override {
    if (!vault_) Event("title " + title.ToString().substr(0, 512));
  }
  void OnRenderProcessTerminated(BrowserRef, TerminationStatus, int, const CefString&) override {
    CancelCheck();
    Event("crash");
  }
  void OnFullscreenModeChange(BrowserRef b, bool enabled) override {
    if (vault_) {
      if (enabled) b->GetHost()->ExitFullscreen(false);
    } else Event(enabled ? "full" : "normal");
  }
  CefRefPtr<CefContextMenuHandler> GetContextMenuHandler() override {return this;}
  void OnBeforeContextMenu(BrowserRef, FrameRef, CefRefPtr<CefContextMenuParams>,
                           CefRefPtr<CefMenuModel> model) override { model->Clear(); }
  CefRefPtr<CefKeyboardHandler> GetKeyboardHandler() override {return this;}
  bool OnPreKeyEvent(BrowserRef b, const CefKeyEvent& e, CefEventHandle, bool*) override {
    if (e.type != KEYEVENT_RAWKEYDOWN) return false;
    if (e.windows_key_code == VK_ESCAPE && b->GetHost()->IsFullscreen()) {
      b->GetHost()->ExitFullscreen(true);
      return true;
    }
    if (vault_ && e.windows_key_code == VK_ESCAPE) { Event("dismiss"); return true; }
    if (!vault_ && (e.modifiers & EVENTFLAG_CONTROL_DOWN) &&
        !(e.modifiers & (EVENTFLAG_ALT_DOWN | EVENTFLAG_SHIFT_DOWN))) {
      switch (e.windows_key_code) {
        case 'L': case 'T': case 'W': case 'D': case 'R':
          Event("key " + std::string(1, static_cast<char>(e.windows_key_code)));
          return true;
      }
    }
    return false;
  }
 private:
  const bool vault_;
  const std::string prefix_;
  CefRefPtr<FieldCheck> check_;
  std::string restriction_;
  ULONGLONG press_until_ = 0;
  CefString press_frame_;
};

// Commands are pulled on the CEF UI thread. Neither side calls a Qt widget
// synchronously across the process boundary.
class Desktop final : public CefTask {
 public:
  explicit Desktop(bool vault) : vault_(vault) {}
  void Start() {
    CefRequestContextSettings settings;
    context_ = CefRequestContext::CreateContext(settings, new Tab(0, vault_));
    if (!context_ || !context_->GetCachePath().empty() || Ask("private") != "ready") {
      CefQuitMessageLoop();
      return;
    }
    CefPostTask(TID_UI, this);
  }
  void Execute() override {
    if (!quitting_) {
      CefRefPtr<Desktop> self(this);
      CefPostTask(TID_FILE_USER_BLOCKING, new Work([self] {
        auto input = Ask("poll");
        CefPostTask(TID_UI, new Work([self, input] { self->Dispatch(input); }));
      }));
    } else Dispatch("");
  }
 private:
  void Dispatch(const std::string& input) {
    if (!quitting_) {
      if (input.empty() || input == "quit") {
        quitting_ = true;
        for (auto& pair : tabs_) pair.second->Close();
      } else {
        std::istringstream lines(input);
        std::string line;
        while (std::getline(lines, line)) Command(line);
      }
    }
    std::erase_if(tabs_, [](const auto& pair) {return pair.second->closed;});
    if (quitting_ && tabs_.empty()) {
      context_ = nullptr;
      CefQuitMessageLoop();
    } else CefPostDelayedTask(TID_UI, this, 25);
  }
 private:
  void Command(const std::string& line) {
    std::istringstream input(line);
    int id = 0;
    std::string op, value;
    if (!(input >> id >> op) || id <= 0) return;
    input >> value;
    if (op == "open") {
      if (tabs_.contains(id) || (vault_ && !tabs_.empty())) return;
      auto parent = reinterpret_cast<HWND>(std::strtoull(value.c_str(), nullptr, 10));
      RECT rect{};
      if (!GetClientRect(parent, &rect)) return;
      CefWindowInfo win;
      win.SetAsChild(parent, CefRect(0, 0, rect.right, rect.bottom));
      win.runtime_style = CEF_RUNTIME_STYLE_ALLOY;
      CefBrowserSettings settings;
      CefRefPtr<Tab> tab(new Tab(id, vault_));
      tabs_[id] = tab;
      std::string url;
      input >> url;
      if (vault_) url = "https://vault.bitwarden.com/";
      auto extra = CefDictionaryValue::Create();
      extra->SetBool("guardPresses", !vault_);
      if (!Allowed(url, vault_) ||
          !CefBrowserHost::CreateBrowser(win, tab, url, settings, extra, context_)) {
        tab->closed = true;
        tab->Event("crash");
      }
      return;
    }
    auto it = tabs_.find(id);
    if (it == tabs_.end()) return;
    auto tab = it->second;
    if (op == "close") return tab->Close();
    auto b = tab->browser;
    if (!b || tab->closing) return;
    auto host = b->GetHost();
    if (op == "size") {
      HWND child = host->GetWindowHandle();
      RECT bounds{};
      if (child && GetClientRect(GetParent(child), &bounds))
        SetWindowPos(child, nullptr, 0, 0, bounds.right, bounds.bottom, SWP_NOACTIVATE | SWP_NOZORDER);
    } else if (op == "focus") host->SetFocus(true);
    else if (op == "exit") host->ExitFullscreen(true);
    else if (!vault_) {
      if (op == "go" && Allowed(value, false)) b->GetMainFrame()->LoadURL(value);
      else if (op == "back") b->GoBack();
      else if (op == "forward") b->GoForward();
      else if (op == "reload") b->Reload();
      else if (op == "field") tab->Probe(value);
      else if (op == "forget") tab->CancelCheck();
      else if (op == "fill") {
        std::string data;
        std::getline(input >> std::ws, data);
        tab->Fill(value, data);
      }
    }
  }
  const bool vault_;
  bool quitting_ = false;
  CefRefPtr<CefRequestContext> context_;
  std::map<int,CefRefPtr<Tab>> tabs_;
  IMPLEMENT_REFCOUNTING(Desktop);
};
