// Renderer-side, desktop tabs only. No global JS API. The closure can only
// report a short-lived restriction to its own browser, never grant a popup.
class PressSignal final : public CefV8Handler {
 public:
  bool Execute(const CefString&, CefRefPtr<CefV8Value>, const CefV8ValueList& args,
               CefRefPtr<CefV8Value>&, CefString&) override {
    auto context = CefV8Context::GetCurrentContext();
    if (!context || args.size() != 1 || !args[0]->IsInt()) return true;
    auto frame = context->GetFrame();
    if (!frame || !frame->IsValid()) return true;
    const char* kind = nullptr;
    switch (args[0]->GetIntValue()) {
      case 0: kind = "Finch.NextPress"; break;
      case 1: kind = "Finch.Field"; break;
      case 2: kind = "Finch.Surface"; break;
      case 3: kind = "Finch.Overlay"; break;
      case 4: kind = "Finch.LocalLink"; break;
      default: return true;
    }
    frame->SendProcessMessage(PID_BROWSER, CefProcessMessage::Create(kind));
    return true;
  }
 private:
  IMPLEMENT_REFCOUNTING(PressSignal);
};

class DesktopRenderer final : public CefApp, public CefRenderProcessHandler {
 public:
  CefRefPtr<CefRenderProcessHandler> GetRenderProcessHandler() override { return this; }
  void OnBrowserCreated(BrowserRef b, CefRefPtr<CefDictionaryValue> extra) override {
    if (extra && extra->GetBool("guardPresses")) enabled_.insert(b->GetIdentifier());
  }
  void OnBrowserDestroyed(BrowserRef b) override { enabled_.erase(b->GetIdentifier()); }
  void OnContextCreated(BrowserRef b, FrameRef, CefRefPtr<CefV8Context> ctx) override {
    if (!enabled_.contains(b->GetIdentifier())) return;
    CefRefPtr<CefV8Value> install;
    CefRefPtr<CefV8Exception> error;
    if (!ctx->Eval(R"JS(
      (signal => {
        const path = Function.prototype.call.bind(Event.prototype.composedPath);
        const matches = Function.prototype.call.bind(Element.prototype.matches);
        const rect = Function.prototype.call.bind(Element.prototype.getBoundingClientRect);
        const style = window.getComputedStyle.bind(window);
        const controls = 'a[href],area[href],button,input,select,summary,label,video[controls],audio[controls],' +
          '[role=link],[role=button],[role=menuitem],[role=tab],[role=option],[role=treeitem]';
        function classify(event) {
          const nodes = path(event);
          let control = false, localLink = false;
          for (const el of nodes) {
            if (!(el instanceof Element)) continue;
            if (matches(el, 'body,html')) break;
            const css = style(el);
            if (css.position === 'fixed' || css.position === 'absolute') {
              const box = rect(el);
              const covers = box.width >= innerWidth * .8 && box.height >= innerHeight * .8;
              // A large invisible hit target takes precedence over link markup.
              if (covers && (+css.opacity <= .05 ||
                  (matches(el, 'a[href]') && !el.hasChildNodes() &&
                   css.backgroundImage === 'none' && css.backgroundColor === 'rgba(0, 0, 0, 0)')))
                return 3;
            }
            if (matches(el, controls)) control = true;
            if (matches(el, 'a[href],area[href]') && el.origin === location.origin &&
                (el.protocol === 'https:' || el.protocol === 'http:') &&
                !matches(el, '[href^="#"],[href=""]')) localLink = true;
          }
          const target = nodes[0];
          if (target instanceof Element && (matches(target,
              'textarea,input:not([type]),input:is([type=text],[type=search],[type=email],[type=url],[type=tel],[type=number],[type=password]),[role=searchbox],[role=textbox]') ||
              (target.isContentEditable && !control))) return 1;
          return localLink ? 4 : control ? 0 : 2;
        }
        let restricted = false;
        window.addEventListener('pointerdown', event => {
          if (!event.isTrusted || !event.isPrimary) return;
          const kind = classify(event);
          if (kind || restricted) signal(kind);
          restricted = kind !== 0;
        }, {capture:true, passive:true});
      })
    )JS", "", 1, install, error) || !install || !install->IsFunction()) return;
    install->ExecuteFunctionWithContext(ctx, nullptr,
        {CefV8Value::CreateFunction("restrictPress", new PressSignal())});
  }
 private:
  std::set<int> enabled_;
  IMPLEMENT_REFCOUNTING(DesktopRenderer);
};
