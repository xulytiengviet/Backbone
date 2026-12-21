"""Backbone Connect: local shared model service, one-click browser pairing."""
from __future__ import annotations

import argparse
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import wave
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk/web"))
import serve

PUBLIC_ORIGIN = "https://xulytiengviet.github.io"
PUBLIC_PAGE = PUBLIC_ORIGIN + "/Backbone/"
MODEL_SHA = "0f71eae8995a940f2ec7173d1ca94767d4a41c3dfda94b1e4a4b7fa3bef543fb"
MODEL_SIZE = 130600042
MODEL_URL = "https://github.com/xulytiengviet/Backbone/releases/download/standalone-v0.2.0-2/Backbone-Hybrid.bbm"
PORT = 8765

def emit(kind, message=""):
    # The launcher recognizes this prefix; never emit credentials or user text.
    print("BB:" + kind + ":" + str(message).replace("\r"," ").replace("\n"," "), flush=True)

def valid_model(file):
    return file.is_file() and file.stat().st_size == MODEL_SIZE and serve.store.digest(file) == MODEL_SHA

def install_model(root, explicit=None, offline=False):
    target = root / "model-packs" / (MODEL_SHA + ".bbm")
    if valid_model(target): return target
    target.parent.mkdir(parents=True,exist_ok=True)
    choices = []
    if explicit: choices.append(Path(explicit))
    descriptor = root / "runtime.json"
    try:
        d = json.loads(descriptor.read_text(encoding="utf-8-sig"))
        path = Path(d["model"]).resolve()
        if d.get("model_sha256")==MODEL_SHA and path.parent == target.parent.resolve():
            choices.append(path)
    except (OSError, ValueError, KeyError, TypeError): pass
    choices += [ROOT / "models" / "Backbone-Hybrid.bbm", Path.home() / "Downloads" / "Backbone-Hybrid.bbm"]
    source = next((x.resolve() for x in choices if valid_model(x)),None)
    fd, name = tempfile.mkstemp(prefix="hybrid-",suffix=".tmp",dir=target.parent)
    os.close(fd)
    tmp=Path(name)
    try:
        if source:
            emit("STATUS","Reusing verified local Hybrid model")
            tmp.unlink()
            try: os.link(source,tmp)
            except OSError: shutil.copyfile(source,tmp)
        elif offline:
            raise FileNotFoundError("Offline mode requires the verified Hybrid model.")
        else:
            emit("STATUS","Downloading Hybrid model once (130.6 MB)")
            req=urllib.request.Request(MODEL_URL,headers={"User-Agent":"Backbone-Connect/0.1"})
            with urllib.request.urlopen(req,timeout=120) as r, tmp.open("wb") as out:
                if not r.geturl().startswith("https://"): raise ValueError("Insecure model redirect")
                total=0; last=-1
                while True:
                    chunk=r.read(1024*1024)
                    if not chunk: break
                    total+=len(chunk)
                    if total>MODEL_SIZE: raise ValueError("Unexpected model size")
                    out.write(chunk)
                    pct=total*100//MODEL_SIZE
                    if pct//5!=last:
                        emit("STATUS",f"Downloading Hybrid model {pct}%")
                        last=pct//5
        if not valid_model(tmp): raise ValueError("Hybrid model SHA-256 mismatch.")
        os.replace(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    return target

class Pairing:
    """Short-lived, one-use random code. Session token never sent in the URL."""
    def __init__(self,ttl=180):
        self.ttl=ttl;self.lock=threading.Lock();self.items={}
    def issue(self):
        with self.lock:
            now=time.monotonic()
            self.items={k:v for k,v in self.items.items() if v>now}
            if len(self.items)>=4:self.items.pop(next(iter(self.items)))
            code=secrets.token_urlsafe(32);self.items[code]=now+self.ttl
            return code
    def consume(self,code):
        if not isinstance(code,str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,64}",code):return False
        with self.lock:
            expires=self.items.pop(code,None)
            return expires is not None and expires>=time.monotonic()

class ConnectServer(serve.Server):
    def __init__(self,port,engine,token):
        # serve.Server fixes its handler type; initialize its base directly.
        self.engine,self.token,self.origins=engine,token,{PUBLIC_ORIGIN}
        self.pairing=Pairing()
        serve.ThreadingHTTPServer.__init__(self,("127.0.0.1",port),ConnectHandler)
        self.hosts={f"127.0.0.1:{self.server_port}",f"localhost:{self.server_port}"}
        self.same_origins={"http://"+h for h in self.hosts}

class ConnectHandler(serve.Handler):
    assets={
        "/":("index.html","text/html; charset=utf-8"),
        "/index.html":("index.html","text/html; charset=utf-8"),
        "/site/app.js":("site/app.js","text/javascript; charset=utf-8"),
        "/site/style.css":("site/style.css","text/css; charset=utf-8"),
        "/site/sample.json":("site/sample.json","application/json"),
        "/site/sample.wav":("site/sample.wav","audio/wav"),
        "/sdk/web/backbone.js":("sdk/web/backbone.js","text/javascript; charset=utf-8"),
        "/sdk/web/backbone.mjs":("sdk/web/backbone.mjs","text/javascript; charset=utf-8"),
    }
    def respond(self,status,body=b"",mime="application/json; charset=utf-8"):
        # Same-origin mirror has external stylesheet and local sample.
        self.send_response(status);self.cors()
        self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; media-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Connection","close");self.end_headers()
        try:
            if body:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):pass
        self.close_connection=True
    def do_GET(self):
        if self.path in self.assets:
            if not self.permitted():self.error(403,"ORIGIN_DENIED","Host or Origin denied.");return
            filename,mime=self.assets[self.path]
            self.respond(200,(ROOT/filename).read_bytes(),mime);return
        super().do_GET()
    def do_OPTIONS(self):
        if self.path!="/v1/pair":return super().do_OPTIONS()
        origin=self.headers.get("Origin")
        headers={h.strip().lower() for h in self.headers.get("Access-Control-Request-Headers","").split(",") if h.strip()}
        if (not self.permitted() or origin not in self.server.origins|self.server.same_origins
            or self.headers.get("Access-Control-Request-Method")!="POST" or not headers<={"content-type"}):
            self.error(403,"ORIGIN_DENIED","Pairing preflight denied.");return
        self.send_response(204);self.cors();self.send_header("Access-Control-Allow-Methods","POST")
        self.send_header("Access-Control-Allow-Headers","Content-Type")
        if self.headers.get("Access-Control-Request-Private-Network")=="true":
            self.send_header("Access-Control-Allow-Private-Network","true")
        self.send_header("Content-Length","0");self.end_headers()
    def do_POST(self):
        if self.path!="/v1/pair":return super().do_POST()
        if not self.permitted() or self.headers.get("Origin") not in self.server.origins|self.server.same_origins:
            self.error(403,"ORIGIN_DENIED","Pairing origin denied.");return
        if self.headers.get_content_type()!="application/json" or self.headers.get("Transfer-Encoding"):
            self.error(415,"CONTENT_TYPE","JSON required.");return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=512:raise ValueError()
            data=json.loads(self.rfile.read(n).decode("utf-8"))
            if not isinstance(data,dict) or set(data)!={"code"}:raise ValueError()
        except (ValueError,UnicodeError,TimeoutError):
            self.error(400,"INVALID_PAIR","Invalid pairing request.");return
        if not self.server.pairing.consume(data["code"]):
            self.error(401,"PAIR_EXPIRED","Pairing code expired or already used. Open Studio again from Connect.");return
        self.json(200,{"token":self.server.token,"api_version":1})

def make_link(server, local=False):
    base=f"http://127.0.0.1:{server.server_port}/" if local else PUBLIC_PAGE
    return base + "#" + urlencode({"pair":server.pairing.issue()})

def open_studio(server, local=False):
    # os.startfile uses the user's default browser on Windows.
    link=make_link(server,local)
    if os.name=="nt":os.startfile(link)
    else:webbrowser.open(link)

def run_smoke(server):
    """Real HTTP pairing, authorization, synth, reuse cache; no browser required."""
    import http.client
    def req(method,path,obj=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=180)
        try:
            body=json.dumps(obj).encode("utf-8") if obj is not None else None
            c.request(method,path,body,headers or {})
            r=c.getresponse();return r.status,r.read()
        finally:c.close()
    code=server.pairing.issue()
    h={"Origin":PUBLIC_ORIGIN,"Content-Type":"application/json"}
    assert req("POST","/v1/pair",{"code":code},{**h,"Origin":"https://evil.example"})[0]==403
    status,body=req("POST","/v1/pair",{"code":code},h)
    assert status==200
    token=json.loads(body)["token"]
    assert req("POST","/v1/pair",{"code":code},h)[0]==401
    auth={**h,"Authorization":"Bearer "+token}
    status,body=req("GET","/v1/voices",headers=auth)
    assert status==200
    voices=json.loads(body)["voices"]
    assert len(voices)>=1
    status,body=req("POST","/v1/tts",{"text":"Xin chào Việt Nam!","voice":"Hải Đăng"},auth)
    assert status==200
    with wave.open(io.BytesIO(body),"rb") as w:
        assert w.getframerate()==48000 and w.getnchannels()==1 and w.getsampwidth()==2
        duration=w.getnframes()/w.getframerate()
        assert duration>0.1
    result={"status":"PASS waveform smoke only","seconds":duration,"sample_rate":48000,"voices":len(voices),"model":MODEL_SHA,"one_time_pairing":"PASS","quality":"not certified"}
    Path("connect-smoke.json").write_text(json.dumps(result,indent=2)+"\n")
    Path("connect-smoke.wav").write_bytes(body)
    emit("SMOKE",json.dumps(result))

def main():
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home",type=Path,default=serve.store.default_root());p.add_argument("--model",type=Path)
    p.add_argument("--offline",action="store_true");p.add_argument("--self-test",action="store_true")
    p.add_argument("--port",type=int,default=PORT);a=p.parse_args()
    try:
        home=a.home.resolve()
        emit("STATUS","Checking shared model")
        model=install_model(home,a.model,a.offline)
        emit("STATUS","Preparing model cache (first start only), then loading AI")
        engine=serve.Engine(model,MODEL_SHA,home,2)
        server=ConnectServer(a.port,engine,secrets.token_urlsafe(32))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        emit("READY","Backbone ready")
        try:
            if a.self_test:run_smoke(server);return 0
            try:open_studio(server,a.offline)
            except OSError:emit("STATUS","Browser could not open; use the Studio buttons.")
            for cmd in sys.stdin:
                cmd=cmd.strip().lower()
                if cmd=="stop":break
                if cmd in ("public","local"):
                    try:open_studio(server,cmd=="local")
                    except OSError:emit("STATUS","Browser could not open; try again.")
        finally:server.shutdown();server.server_close();thread.join()
    except Exception as e:
        emit("ERROR",str(e));return 1
    return 0

if __name__=="__main__":raise SystemExit(main())
