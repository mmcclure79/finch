// Renderer-side, desktop tabs only. No global JS API. The closure can only
// report a short-lived restriction to its own browser, never grant a popup.
class FieldSignal final : public CefV8Handler {
 public:
  bool Execute(const CefString&, CefRefPtr<CefV8Value>, const CefV8ValueList& args,
               CefRefPtr<CefV8Value>&, CefString&) override {
    auto context = CefV8Context::GetCurrentContext();
    if (!context || args.size() != 1 || !args[0]->IsBool()) return true;
    auto frame = context->GetFrame();
    if (frame && frame->IsValid())
      frame->SendProcessMessage(PID_BROWSER, CefProcessMessage::Create(
          args[0]->GetBoolValue() ? "Finch.Field" : "Finch.NextPress"));
    return true;
  }
 private:
  IMPLEMENT_REFCOUNTING(FieldSignal);
};

class DesktopRenderer final : public CefApp, public CefRenderProcessHandler {
 public:
  CefRefPtr<CefRenderProcessHandler> GetRenderProcessHandler() override { return this; }
  void OnBrowserCreated(BrowserRef b, CefRefPtr<CefDictionaryValue> extra) override {
    if (extra && extra->GetBool("guardFields")) enabled_.insert(b->GetIdentifier());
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
        let restricted = false;
        window.addEventListener('pointerdown', event => {
          if (!event.isTrusted || !event.isPrimary) return;
          const target = path(event)[0];
          if (!(target instanceof Element)) return;
          const field = matches(target, 'textarea,input:not([type]),input:is([type=text],[type=search],[type=email],[type=url],[type=tel],[type=number],[type=password]),[role=searchbox],[role=textbox]') || target.isContentEditable;
          if (field || restricted) signal(!!field);
          restricted = !!field;
        }, {capture:true, passive:true});
      })
    )JS", "", 1, install, error) || !install || !install->IsFunction()) return;
    install->ExecuteFunctionWithContext(ctx, nullptr,
        {CefV8Value::CreateFunction("restrictField", new FieldSignal())});
  }
 private:
  std::set<int> enabled_;
  IMPLEMENT_REFCOUNTING(DesktopRenderer);
};
