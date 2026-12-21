"""Backbone 1.0 release-candidate speech service. IPv4 loopback only."""
import argparse
import hmac
import hashlib
import unicodedata
import io
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
sys.path.insert(0, str(HERE / "vendor"))
from backbone import store
try:
    from .jobs import Scheduler, QueueFull, NotFound, MAX_DOCUMENT
except ImportError:
    from jobs import Scheduler, QueueFull, NotFound, MAX_DOCUMENT

KNOWN = {
    "02f3d8f7fc0a02e6a48f476db03d8140df7d681d33aa6d91210b9b34898dfdcf": "full-t5",
    "0f71eae8995a940f2ec7173d1ca94767d4a41c3dfda94b1e4a4b7fa3bef543fb": "backbone-t5",
}
MAX_TEXT = 240
MAX_BODY = 32768
LEGACY_MAX_BODY = 16384
ROUTES = {"/v1/status", "/v1/voices", "/v1/tts", "/v1/models", "/v1/capabilities", "/v1/jobs"}
JOB_PATH = re.compile(r"/v1/jobs/([A-Za-z0-9_-]{24})(/audio)?")
VERSION = "1.0.0-rc.1"

def stable_voice_id(name):
    return "vi.preset." + hashlib.sha256(unicodedata.normalize("NFC",name).encode("utf-8")).hexdigest()[:24] + ".v1"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/backbone.js": ("backbone.js", "text/javascript; charset=utf-8"),
    "/backbone.mjs": ("backbone.mjs", "text/javascript; charset=utf-8"),
    "/demo.js": ("demo.js", "text/javascript; charset=utf-8")
}

def validate_origin(value):
    p = urlsplit(value)
    if (not p.hostname or p.username or p.password or p.path or p.query or p.fragment
            or (p.scheme != "https" and not (p.scheme == "http" and p.hostname in {"127.0.0.1", "localhost", "::1"}))
            or value != f"{p.scheme}://{p.netloc}"):
        raise ValueError("Use exact HTTPS or loopback HTTP origin without trailing slash.")
    _ = p.port
    return value

def model_path(root, chosen, expected):
    if chosen is None:
        descriptor = json.loads((root / "runtime.json").read_text(encoding="utf-8-sig"))
        if descriptor.get("schema") != "backbone-system/2" or descriptor.get("abi") != 131072:
            raise ValueError("Unsupported runtime descriptor.")
        chosen = Path(descriptor["model"])
        expected = expected or descriptor["model_sha256"]
        if chosen.resolve().parent != (root / "model-packs").resolve() or expected not in KNOWN:
            raise ValueError("Untrusted descriptor. Use --model with trusted --sha256 for a custom pack.")
    chosen = Path(chosen).expanduser().resolve()
    actual = store.digest(chosen)
    if expected is None and actual in KNOWN:
        expected = actual
    if not isinstance(expected,str) or not re.fullmatch("[a-fA-F0-9]{64}",expected) or actual != expected.lower():
        raise ValueError("Untrusted model checksum. Supply --sha256 from verified release.")
    return chosen, actual

def cache_files(folder):
    names = set(store.read_manifest()) | {"BACKBONE-EXPERIMENTAL.json","voices_v3_turbo.json"}
    return {n:store.digest(folder/n) for n in sorted(names)}

def materialized_pack(root, model, sha, allow_full=False):
    from backbone import bundle
    reader = bundle.Reader(model)
    meta = reader.manifest(); mode = meta.get("mode")
    if (meta.get("schema") != "backbone-standalone/2" or mode not in {"full-t5","backbone-t5","fp32"}
        or "preset_catalog" not in meta or (sha in KNOWN and KNOWN[sha] != mode)):
        raise ValueError("Unsupported BBMOD2 speech pack.")
    if mode == "full-t5" and not allow_full:
        raise ValueError("Full-T5 quality regression: use Hybrid or explicitly --allow-full-t5 for research.")
    reader.verify()
    parent = root / "compat-cache"; parent.mkdir(parents=True,exist_ok=True)
    target = parent / sha
    def verify():
        report = json.loads((target/"web-cache.json").read_text(encoding="utf-8"))
        if report != {"schema":"backbone-web-cache/1","model_sha256":sha,"files":cache_files(target)}:
            raise ValueError("Cache integrity failure. Remove the affected cache directory and restart.")
        marker = json.loads((target/"BACKBONE-EXPERIMENTAL.json").read_text(encoding="utf-8"))
        if marker["bundle_sha256"] != sha or marker["mode"] != mode:
            raise ValueError("Cache/model mismatch.")
    if not target.exists():
        work = Path(tempfile.mkdtemp(prefix=".web-",dir=parent))
        try:
            output = work / "export"
            bundle.materialize(model,output)
            report = {"schema":"backbone-web-cache/1","model_sha256":sha,"files":cache_files(output)}
            (output/"web-cache.json").write_text(json.dumps(report),encoding="utf-8")
            try: output.rename(target)
            except OSError:
                if not target.is_dir(): raise
        finally: shutil.rmtree(work,ignore_errors=True)
    verify()
    return target,mode

class Busy(Exception): pass

class Engine:
    def __init__(self,model,sha,root,threads,allow_full=False):
        import numpy as np
        from turbo.runtime import OnnxV3LiteEngine
        from vieneu_utils.core_utils import strip_encoder_pad_frame
        self.cache,self.mode = materialized_pack(root,model,sha,allow_full)
        catalog = json.loads((self.cache/"voices_v3_turbo.json").read_text(encoding="utf-8"))["presets"]
        self.presets = {n:(strip_encoder_pad_frame(np.asarray(p["codes"],dtype=np.int64)),p["speaker_emb"]) for n,p in catalog.items()}
        if not self.presets: raise ValueError("No preset voices.")
        self.default = "Hải Đăng" if "Hải Đăng" in self.presets else next(iter(self.presets))
        self.engine = OnnxV3LiteEngine(self.cache,threads=threads)
        self.engine.babble_retries = 0
        self.sha,self.np,self.lock = sha,np,threading.Lock()
    def status(self):
        return {"api_version":1,"sdk_version":VERSION,"runtime":VERSION,"engine":"backbone-onnx-compat",
                "ready":True,"model_mode":self.mode,"model_sha256":self.sha,"sample_rate":48000,
                "max_text_chars":MAX_TEXT,"quality":"experimental_not_certified","clone":False,"offline_model":True}
    def list_voices(self):
        return [{"id":n,"stable_id":stable_voice_id(n),"name":n,"language":"vi-VN","default":n==self.default,"kind":"preset","sample_rate":48000,"quality":"experimental_not_certified"} for n in self.presets]
    def synthesize(self,text,voice):
        if not self.lock.acquire(blocking=False): raise Busy()
        try:
            np=self.np; codes,anchor=self.presets[voice]
            audio=np.asarray(self.engine.infer(text=text,ref_codes=codes,speaker_emb=anchor,max_new_frames=300)).ravel()
            if not len(audio) or not np.all(np.isfinite(audio)) or np.max(np.abs(audio))<0.0001:
                raise ValueError("Empty, silent or invalid audio.")
            dest=io.BytesIO()
            with wave.open(dest,"wb") as w:
                w.setparams((1,2,48000,0,"NONE","not compressed"))
                w.writeframes((np.clip(audio,-1,1)*32767).astype("<i2").tobytes())
            return dest.getvalue()
        finally: self.lock.release()

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port,engine,token,origins=(),queue_capacity=4,handler=None):
        self.engine,self.token,self.origins=engine,token,set(origins)
        super().__init__(("127.0.0.1",port),handler or Handler)
        self.hosts={f"127.0.0.1:{self.server_port}",f"localhost:{self.server_port}"}
        self.same_origins={"http://"+h for h in self.hosts}
        self.scheduler=Scheduler(engine,capacity=queue_capacity)
        self.request_slots=threading.BoundedSemaphore(32)
    def process_request(self,request,client_address):
        if not self.request_slots.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,client_address)
        except BaseException:
            self.request_slots.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.request_slots.release()
    def server_close(self):
        super().server_close()
        if hasattr(self,"scheduler"):self.scheduler.close()

class Handler(BaseHTTPRequestHandler):
    server_version="BackboneWeb/1.0"; sys_version=""
    def setup(self):
        super().setup(); self.connection.settimeout(10)
    def log_message(self,*args): pass  # never log request text or tokens
    def permitted(self):
        origin=self.headers.get("Origin")
        return self.headers.get("Host") in self.server.hosts and (origin is None or origin in self.server.origins|self.server.same_origins)
    def cors(self):
        origin=self.headers.get("Origin")
        if origin in self.server.origins|self.server.same_origins:
            self.send_header("Access-Control-Allow-Origin",origin);self.send_header("Vary","Origin")
    def respond(self,status,body=b"",mime="application/json; charset=utf-8"):
        self.send_response(status);self.cors()
        self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; media-src blob:; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Connection","close");self.end_headers()
        try:
            if body:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,TimeoutError): pass
        self.close_connection=True
    def json(self,status,obj):self.respond(status,json.dumps(obj,ensure_ascii=False).encode("utf-8"))
    def error(self,status,code,message):self.json(status,{"code":code,"message":message})
    def auth(self):
        if not self.permitted():
            self.error(403,"ORIGIN_DENIED","Host or Origin denied.");return False
        supplied=self.headers.get("Authorization","")
        if not hmac.compare_digest(supplied.encode("utf-8"),("Bearer "+self.server.token).encode("utf-8")):
            self.error(401,"UNAUTHORIZED","Session token required.");return False
        return True
    def owner(self):
        # Jobs are scoped by origin; this is not an isolation boundary for
        # applications hosted on the same origin. Local tokens are trusted.
        return self.headers.get("Origin") or "local-client"
    def do_OPTIONS(self):
        job=JOB_PATH.fullmatch(self.path)
        methods={"POST"} if self.path in {"/v1/tts","/v1/jobs"} else {"GET"}
        if job and not job[2]:methods.add("DELETE")
        method=self.headers.get("Access-Control-Request-Method")
        headers={h.strip().lower() for h in self.headers.get("Access-Control-Request-Headers","").split(",") if h.strip()}
        if (not self.permitted() or not self.headers.get("Origin") or (self.path not in ROUTES and not job)
            or method not in methods or not headers<={"authorization","content-type"}):
            self.error(403,"ORIGIN_DENIED","Preflight denied.");return
        self.send_response(204);self.cors()
        self.send_header("Access-Control-Allow-Methods",method)
        self.send_header("Access-Control-Allow-Headers","Authorization, Content-Type")
        if self.headers.get("Access-Control-Request-Private-Network")=="true":
            self.send_header("Access-Control-Allow-Private-Network","true")
        self.send_header("Access-Control-Max-Age","300");self.send_header("Content-Length","0");self.end_headers()
    def do_GET(self):
        if not self.permitted():self.error(403,"ORIGIN_DENIED","Host or Origin denied.");return
        if self.path in STATIC:
            name,mime=STATIC[self.path];self.respond(200,(HERE/name).read_bytes(),mime);return
        if self.path not in ROUTES and not JOB_PATH.fullmatch(self.path):
            self.error(404,"NOT_FOUND","Route not found.");return
        if not self.auth():return
        engine=self.server.engine
        if self.path=="/v1/status":self.json(200,engine.status())
        elif self.path=="/v1/voices":self.json(200,{"voices":engine.list_voices()})
        elif self.path=="/v1/capabilities":
            self.json(200,{"api_version":1,"runtime":VERSION,"formats":["wav"],"sample_rate":48000,
                           "max_text_chars":MAX_TEXT,"max_document_chars":MAX_DOCUMENT,"jobs":True,
                           "queue_capacity":self.server.scheduler.capacity,"cancellation":"between_segments",
                           "streaming":False,"clone":False,"native_tts":False,"quality":"experimental_not_certified"})
        elif self.path=="/v1/models":
            info=engine.status()
            self.json(200,{"models":[{"sha256":info["model_sha256"],"mode":info["model_mode"],
                                     "active":True,"engine":info["engine"],"quality":info["quality"]}]})
        elif (job:=JOB_PATH.fullmatch(self.path)):
            try:
                state=self.server.scheduler.status(job[1],self.owner())
                if not job[2]:self.json(200,state)
                elif state["state"]=="done":
                    audio=self.server.scheduler.audio(job[1],self.owner())
                    self.respond(200,audio,"audio/wav")
                else:self.error(409,"JOB_NOT_READY","Audio is not available.")
            except NotFound:self.error(404,"NOT_FOUND","Job not found or expired.")
        else:self.error(404,"NOT_FOUND","Route not found.")
    def read_request(self,limit):
        if self.headers.get_content_type()!="application/json" or self.headers.get("Transfer-Encoding"):
            self.error(415,"CONTENT_TYPE","Use JSON and Content-Length.");return
        try:size=int(self.headers.get("Content-Length","0"))
        except ValueError:size=0
        if not 0<size<=(LEGACY_MAX_BODY if limit==MAX_TEXT else MAX_BODY):self.error(413,"BODY_SIZE","Invalid body length.");return
        try:
            data=json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(data,dict) or not set(data)<={"text","voice"}:raise ValueError()
            text=data.get("text")
            if not isinstance(text,str) or not 1<=len(text.strip())<=limit:raise ValueError()
            text=text.strip();text.encode("utf-8")
            if any(ord(c)<32 and c not in "\n\r\t" for c in text):raise ValueError()
            voice=data.get("voice",self.server.engine.default)
            voices=self.server.engine.presets
            if isinstance(voice,str) and voice not in voices:
                voice=next((n for n in voices if stable_voice_id(n)==voice),None)
            if not isinstance(voice,str) or voice not in voices:
                self.error(400,"INVALID_VOICE","Select a bundled preset.");return
            return text,voice
        except (ValueError,UnicodeError,TimeoutError):
            self.error(400,"INVALID_TEXT",f"Provide 1–{limit} text characters and optional voice.")
    def do_POST(self):
        if self.path not in {"/v1/tts","/v1/jobs"}:self.error(404,"NOT_FOUND","Route not found.");return
        if not self.auth():return
        async_job=self.path=="/v1/jobs"
        parsed=self.read_request(MAX_DOCUMENT if async_job else MAX_TEXT)
        if parsed is None:return
        scheduler=self.server.scheduler;owner=self.owner()
        try:key=scheduler.submit(owner,*parsed)
        except QueueFull:self.error(429,"BUSY","Inference queue is full.");return
        if async_job:
            self.json(202,{"id":key,"state":"queued"});return
        try:
            if not scheduler.wait(key,owner,180):
                scheduler.cancel(key,owner);self.error(504,"TIMEOUT","Inference deadline exceeded.");return
            if scheduler.status(key,owner)["state"]=="done":
                self.respond(200,scheduler.audio(key,owner),"audio/wav")
            else:self.error(500,"SYNTHESIS_FAILED","Model synthesis failed.")
        except NotFound:self.error(410,"JOB_EXPIRED","Job expired.")
        finally:
            try:scheduler.discard(key,owner)
            except NotFound:pass
    def do_DELETE(self):
        if not self.auth():return
        job=JOB_PATH.fullmatch(self.path)
        if not job or job[2]:self.error(404,"NOT_FOUND","Route not found.");return
        try:self.json(200,self.server.scheduler.cancel(job[1],self.owner()))
        except NotFound:self.error(404,"NOT_FOUND","Job not found or expired.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path);p.add_argument("--sha256")
    p.add_argument("--home",type=Path,default=store.default_root());p.add_argument("--port",type=int,default=8765)
    p.add_argument("--threads",type=int,choices=range(1,9),default=2)
    p.add_argument("--allow-origin",action="append",default=[])
    p.add_argument("--allow-full-t5",action="store_true")
    p.add_argument("--queue-capacity",type=int,choices=range(1,9),default=4)
    a=p.parse_args()
    if not 0<=a.port<=65535:p.error("Invalid port.")
    try:
        origins=[validate_origin(o) for o in a.allow_origin];root=a.home.expanduser().resolve()
        model,sha=model_path(root,a.model,a.sha256)
        token=os.environ.get("BACKBONE_WEB_TOKEN") or secrets.token_urlsafe(32)
        if not re.fullmatch(r"[A-Za-z0-9._~-]{32,256}",token):raise ValueError("Invalid session token.")
        print("Preparing verified BBMOD2 compatibility cache...",flush=True)
        engine=Engine(model,sha,root,a.threads,a.allow_full_t5);server=Server(a.port,engine,token,origins,a.queue_capacity)
    except Exception as e:p.exit(1,f"Backbone startup failed: {e}\n")
    print(f"Backbone Web: http://127.0.0.1:{server.server_port}/\nSession token (keep private): {token}\nModel: {engine.mode}\nCache: {engine.cache}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=="__main__":main()
