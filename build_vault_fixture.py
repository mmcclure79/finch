"""Build a separate local login test host. Never ship it in a browser package."""
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
HANDLER = r'''  CefRefPtr<CefResourceHandler> GetResourceHandler(BrowserRef,FrameRef,RequestRef r) override {
    static char html[] = R"HTML(<!doctype html><title>ready</title>
      <form method=post><input name=u autocomplete=username><input name=p type=password>
      <button>Submit</button></form>
      <script>
      const f=document.forms[0];
      f.onsubmit=()=>{document.title="unsafe";return false};
      if(location.pathname==='/bad')f.action='https://other.invalid/';
      if(location.pathname==='/more')f.appendChild(f.p.cloneNode());
      if(location.pathname==='/changed')setTimeout(()=>{f.p.replaceWith(f.p.cloneNode());document.title='swapped'},1800);
      f.oninput=()=>document.title=f.u.value==='dummy-two@example.invalid' && f.p.value==='p@ss"word test'?'filled':'wrong';
      if(['/first','/named','/override'].includes(location.pathname)){f.p.remove(); f.oninput=()=>document.title=f.u.value==='dummy-two@example.invalid'?'filled':'wrong'}
      if(location.pathname==='/second'){f.u.remove(); f.oninput=()=>document.title=f.p.value==='p@ss"word test'?'filled':'wrong'}
      if(['/named','/override','/first','/second'].includes(location.pathname)){
        f.removeAttribute('method');
        const input=f.querySelector('input');
        if(location.pathname!=='/named')input.removeAttribute('name');
        if(location.pathname==='/override')f.querySelector('button').setAttribute('formmethod','get');
        if(location.pathname==='/first')input.autocomplete='username webauthn';
        if(location.pathname==='/first'||location.pathname==='/second')
          f.oninput=()=>document.title=input.value===(input.type==='password'?'p@ss"word test':'dummy-two@example.invalid')?'filled':'wrong';
      }
      if(location.pathname==='/amazon'){
        f.p.remove();
        const u=f.u;
        u.name='email';u.autocomplete='webauthn';
        f.oninput=()=>document.title=u.value==='dummy-two@example.invalid'?'filled':'wrong';
      }
      if(['/auto','/script'].includes(location.pathname)){
        const u=f.u,p=f.p,b=f.querySelector('button');
        p.remove();p.autocomplete='current-password';
        u.style.marginLeft='200px';
        b.style='position:absolute;left:0;top:0;width:145px;height:100px';
        b.type='button';b.textContent='Continue';
        b.onclick=()=>{u.remove();b.remove();f.append(p);document.title='next'};
        f.oninput=()=>{
          if(p.isConnected)document.title=p.value==='p@ss"word test'?'automatic':'wrong';
          else if(u.value==='dummy-two@example.invalid'){
            document.title='filled';
            if(location.pathname==='/script')setTimeout(()=>b.click(),300);
          }
        };
      }
      if(location.pathname.startsWith('/v3/signin/')){
        const mode=location.search;
        const password=()=>{
          document.body.innerHTML='<div id="displayedIdentifier"></div><input name=Passwd type=password autocomplete=current-password>';
          document.querySelector('div').textContent=mode==='?other'?'dummy-one':'dummy-two@example.invalid';
          if(['?switcher','?ambiguous','?mismatch','?hidden'].includes(mode)){
            document.querySelector('div').outerHTML='<main><div role=link><span>dummy-two@example.invalid</span></div><div id=passwordNext></div></main><input hidden id=identifierId value=dummy-two@example.invalid>';
            if(mode==='?switcher'){
              const label=document.querySelector('span');
              label.style.pointerEvents='none';
              setTimeout(()=>{label.style.pointerEvents='auto'},950);
            }
            if(mode==='?hidden')document.querySelector('span').hidden=true;
            if(mode==='?ambiguous')document.querySelector('main').insertAdjacentHTML('beforeend','<span>other@example.invalid</span>');
            if(mode==='?mismatch')document.querySelector('#identifierId').value='other@example.invalid';
          }
          document.querySelector('input[type=password]').oninput=e=>document.title=e.target.value==='p@ss"word test'?'automatic':'wrong';
          document.title='next';
        };
        if(location.pathname.endsWith('/identifier')){
          document.body.innerHTML='<input id=identifierId type=email autocomplete=username style="margin-left:200px"><div id=identifierNext><button style="position:absolute;left:0;top:0;width:145px;height:100px">Next</button></div>';
          const button=document.querySelector('button');
          button.onclick=()=>{
            const target='/v3/signin/challenge/'+(mode==='?otp'?'totp':'pwd')+mode;
            if(mode==='?reload') location.assign(target);
            else {history.pushState(null,'',target);setTimeout(password,400)}
          };
          document.querySelector('input').oninput=()=>{
            document.title='filled';
            if(mode==='?script')setTimeout(()=>button.click(),150);
          };
        } else password();
      }
      </script>)HTML";
    if (!r->GetURL().ToString().starts_with("https://login.finch.invalid/")) return nullptr;
    return new CefStreamResourceHandler("text/html",CefStreamReader::CreateForData(html,sizeof(html)-1));
  }
'''


def main():
    if not os.environ.get("FINCH_CEF_SDK"):
        raise SystemExit("Set FINCH_CEF_SDK to the codec-enabled SDK.")
    src = ROOT / "cef"
    target = ROOT / "build/vault-fixture"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "click_guard.inc", target / "click_guard.inc")
    # Map the sign-in policy to our reserved fixture host. Never intercept
    # requests to a real identity provider or modify the pinned Vault files.
    cmake = (src / "CMakeLists.txt").read_text().replace("file(CONFIGURE OUTPUT",
        'string(REPLACE "accounts.google.com" "login.finch.invalid" LOGIN_SOURCE "${LOGIN_SOURCE}")\nfile(CONFIGURE OUTPUT')
    (target / "CMakeLists.txt").write_text(cmake)
    for name, marker, addition in (
        ("main.cc", "#include <windows.h>",
         '#include <windows.h>\n#include "include/wrapper/cef_stream_resource_handler.h"'),
        ("desktop.inc", "  cef_return_value_t OnBeforeResourceLoad",
         HANDLER + "  cef_return_value_t OnBeforeResourceLoad"),
    ):
        code = (src / name).read_text()
        if code.count(marker) != 1:
            raise ValueError("Check fixture insertion point in " + name)
        (target / name).write_text(code.replace(marker, addition).replace(
            "accounts.google.com", "login.finch.invalid"))
    script = (src / "build.cmd").read_text()
    if script.count("cmake -S cef") != 1 or script.count(r"build\codecs") != 1:
        raise ValueError("Check test build paths")
    script = script.replace("cmake -S cef", "cmake -S build/vault-fixture")
    cmd = target.parent / "vault-fixture.cmd"
    cmd.write_text(script.replace(r"build\codecs", r"build\vault-native"))
    subprocess.run([cmd], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
