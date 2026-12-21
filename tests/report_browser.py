"""Local UI check with fictional socket/media fixtures. No real stranger or camera."""
import os
from playwright.sync_api import sync_playwright
base=os.environ.get("SODI_PREVIEW","http://127.0.0.1:4187")
socket_fixture="""
window.reportAccept = false;
window.io = function() {
  const listeners = {};
  return {
    on(event,handler){listeners[event]=handler},
    timeout(){return this},
    disconnect(){},
    emit(event,data,callback){
      if(event==='find_partner'){
        setTimeout(()=>{callback?.(null,{ok:true});listeners.matched?.({room:'fictional-room',tag:'test',initiator:false})},40);
      }else if(event==='report_user'){
        setTimeout(()=>callback?.(null,{ok:window.reportAccept}),650);
      }
    }
  };
};
"""
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/tmp/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process","--no-zygote"])
 page=browser.new_page(viewport={"width":390,"height":850})
 page.add_init_script("""
 Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async()=>new MediaStream()});
 window.RTCPeerConnection=class {
  constructor(){this.connectionState='connected';setTimeout(()=>this.onconnectionstatechange?.(),50)}
  addTrack(){}
  close(){}
 };
 """)
 def route(r):
  if r.request.url.startswith(base):
   r.continue_()
  elif "socket.io.min.js" in r.request.url:
   r.fulfill(content_type="application/javascript",body=socket_fixture)
  else:r.abort()
 page.route("**/*",route)
 errors=[]
 page.on("pageerror",lambda e:errors.append(str(e)))
 for width in (390,1440):
  page.set_viewport_size({"width":width,"height":850})
  page.goto(base)
  if page.locator("#ageConfirmBtn").is_visible():page.locator("#ageConfirmBtn").click()
  page.locator("#requestPermissionBtn").click()
  page.locator("#startBtn").click()
  page.wait_for_timeout(140)
  page.locator("#reportBtn").click()
  page.locator('[data-reason="spam"]').click()
  page.locator("#reportConfirmBtn").click()
  assert not page.locator("#reportThanksModal").is_visible()
  assert page.locator("#startBtn").is_disabled()
  page.get_by_text("Report could not be confirmed. Your call has ended.",exact=True).wait_for()
  assert not page.locator("#reportThanksModal").is_visible()
  page.evaluate("window.reportAccept=true")
  page.locator("#startBtn").click()
  page.wait_for_timeout(140)
  page.locator("#reportBtn").click()
  page.locator('[data-reason="spam"]').click()
  page.locator("#reportConfirmBtn").click()
  assert not page.locator("#reportThanksModal").is_visible()
  page.locator("#reportThanksModal").wait_for(state="visible")
  assert page.locator("#reportThanksModalTitle").inner_text()=="Report Submitted"
  print("Server report acknowledgement UI fixture passed:",width)
 assert not errors,errors
 browser.close()
