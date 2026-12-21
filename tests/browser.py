from playwright.sync_api import sync_playwright, expect
import json,urllib.request,os,tempfile,subprocess,sys,time
from pathlib import Path
BASE='http://127.0.0.1:5197'
def health():
    return json.load(urllib.request.urlopen(BASE+'/health'))
def ready(page):
    page.goto(BASE)
    expect(page.locator('#ageModal')).to_be_visible()
    assert page.evaluate('!socket.connected && !localStream')
    page.locator('#ageConfirmBtn').click()
    expect(page.locator('#welcomeModal')).to_be_visible()
    assert page.evaluate('!socket.connected && !localStream')
    page.locator('#requestPermissionBtn').click()
    expect(page.locator('#welcomeModal')).to_be_hidden(timeout=10000)
    assert page.evaluate('!socket.connected && localStream.getTracks().length===2')
    expect(page.locator('#startBtn')).to_be_enabled()
def connect(a,b):
    a.locator('#startBtn').click()
    expect(a.locator('#statusText')).to_contain_text('Searching',timeout=12000)
    b.locator('#startBtn').click()
    expect(a.locator('#statusText')).to_have_text('Connected',timeout=26000)
    expect(b.locator('#statusText')).to_have_text('Connected',timeout=26000)
    for page in (a,b):
        page.wait_for_function("remoteVideo.videoWidth > 0 && remoteVideo.readyState >= 2",timeout=15000)
        expect(page.locator('#chatInput')).to_be_enabled(timeout=15000)
        assert page.evaluate("peerConnection.connectionState==='connected' && peerConnection.getReceivers().length>=2")
    assert health()['rooms']==1
def stopped(page):
    page.wait_for_function('localStream===null && localVideo.srcObject===null && peerConnection===null')
    expect(page.locator('#startBtn')).to_be_enabled()
def run_browser():
  with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('SODI_CHROMIUM_PATH') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--single-process','--no-zygote','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--disable-features=WebRtcHideLocalIpsWithMdns','--allow-loopback-in-peer-connection'])
    context=browser.new_context(service_workers='block',permissions=['camera','microphone'])
    a=context.new_page();b=context.new_page()
    a.set_viewport_size({'width':390,'height':844})
    b.set_viewport_size({'width':1440,'height':900})
    errors=[];external=[]
    for page in (a,b):
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.on('request',lambda r: external.append(r.url) if not r.url.startswith(BASE) else None)
    denied=context.new_page();denied.goto(BASE);denied.locator('#ageDenyBtn').click();expect(denied.get_by_text('Access Denied')).to_be_visible();denied.close()
    assert health()['online']==0
    ready(a);ready(b)
    assert health()['online']==0
    connect(a,b)
    print('PASS real two-browser WebRTC direct audio/video and data channel',flush=True)
    a.locator('#chatInput').fill('local isolated test message')
    a.locator('#chatSendBtn').click()
    expect(b.locator('.message.them')).to_have_text('local isolated test message')
    a.locator('#toggleMic').click()
    assert a.evaluate('localStream.getAudioTracks().every(t=>!t.enabled)')
    a.locator('#toggleCam').click()
    assert a.evaluate('localStream.getVideoTracks().every(t=>!t.enabled)')
    a.locator('#mirrorBtn').click()
    assert a.evaluate('remoteVideo.classList.contains("mirrored")')
    a.locator('#muteStrangerBtn').click()
    assert a.evaluate('remoteVideo.srcObject.getAudioTracks().every(t=>!t.enabled)')
    a.locator('#qualityBtn').click()
    print('PASS text chat and media controls',flush=True)
    a.locator('#reportBtn').click()
    expect(a.locator('#reportModal')).to_be_visible()
    a.locator('[data-reason=spam]').click()
    a.locator('#reportConfirmBtn').click()
    expect(a.locator('#reportThanksModal')).to_be_visible(timeout=8000)
    stopped(a);stopped(b)
    assert health()['rooms']==0 and health()['reports_session']==1
    print('PASS confirmed report disconnects both media streams',flush=True)
    # Start from report thank-you, cancel without a partner.
    a.locator('#reportThanksOk').click()
    expect(a.locator('#statusText')).to_contain_text('Searching',timeout=12000)
    a.locator('#endBtn').click()
    stopped(a)
    assert health()['waiting']==0
    print('PASS cancel search stops camera and removes queued session',flush=True)
    connect(a,b)
    a.locator('#endBtn').click()
    stopped(a);stopped(b)
    assert health()['rooms']==0
    print('PASS second isolated call reconnects and clean End stops both peers',flush=True)
    connect(a,b)
    a.close()
    stopped(b)
    assert health()['rooms']==0
    print('PASS abrupt browser close releases peer room and media',flush=True)
    assert not errors,errors
    assert not external,external
    assert b.evaluate("document.querySelector('#screenshotBtn')===null")
    browser.close()

if __name__ == "__main__":
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as runtime:
        env=dict(os.environ,SODI_ADMIN_PASSWORD="test-only-admin",SODI_DISABLE_STUN="1",SODI_TURN_API_KEY="",RENDER="false")
        server=subprocess.Popen([sys.executable,"-m","gunicorn","-w","1","--threads","100","--bind","127.0.0.1:5197","--pythonpath",str(root),"app:app"],cwd=runtime,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    if health()["status"] == "ok":break
                except OSError: time.sleep(.2)
            else: raise RuntimeError("Local SODI server did not start")
            run_browser()
        finally:
            server.terminate()
            server.wait(timeout=10)
