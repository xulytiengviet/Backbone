"""Backbone HTTP client; Python 3.11+, standard library only."""
import io
import json
import re
import wave
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError

class BackboneError(RuntimeError):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Client:
    def __init__(self, token, endpoint="http://127.0.0.1:8765", timeout=180):
        u = urlsplit(endpoint)
        if (not u.hostname or u.username or u.password or u.query or u.fragment or
            (u.scheme != "https" and not (u.scheme == "http" and u.hostname in {"127.0.0.1","localhost","::1"}))):
            raise ValueError("Use HTTPS or HTTP on loopback")
        if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9._~-]{1,256}",token):
            raise ValueError("Invalid token")
        self.endpoint, self.token, self.timeout = endpoint.rstrip("/"), token, timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, path, body=None, method="GET", audio=False):
        headers = {"Authorization": "Bearer "+self.token}
        encoded = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            encoded = json.dumps(body,ensure_ascii=False).encode("utf-8")
        req = Request(self.endpoint+path, data=encoded, headers=headers, method=method)
        try:
            with self.opener.open(req,timeout=self.timeout) as response:
                limit = 32*1024*1024+100 if audio else 1024*1024
                data = response.read(limit+1)
                if len(data)>limit:
                    raise ValueError("Response too large")
                if audio:
                    if response.headers.get_content_type()!="audio/wav":
                        raise ValueError("Expected WAV")
                    with wave.open(io.BytesIO(data),"rb") as w:
                        if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,48000) or not w.getnframes():
                            raise ValueError("Invalid audio")
                        if len(w.readframes(w.getnframes()))!=2*w.getnframes():
                            raise ValueError("Truncated audio")
                    return data
                return json.loads(data)
        except HTTPError as e:
            try: error=json.loads(e.read(16384))
            except (ValueError,UnicodeError): error={}
            raise BackboneError(e.code,error.get("code","HTTP_ERROR"),error.get("message",f"HTTP {e.code}")) from None

    def ready(self):
        data=self._request("/v1/status")
        if data.get("api_version")!=1 or data.get("ready") is not True:
            raise ValueError("Incompatible runtime")
        return data
    def voices(self): return self._request("/v1/voices")["voices"]
    def capabilities(self): return self._request("/v1/capabilities")
    def models(self): return self._request("/v1/models")["models"]
    @staticmethod
    def _body(text,voice):
        return {"text":text, **({} if voice is None else {"voice":voice})}
    @staticmethod
    def _job(id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{24}",id): raise ValueError("Invalid job ID")
        return "/v1/jobs/"+id
    def synthesize(self,text,voice=None):
        return self._request("/v1/tts",self._body(text,voice),"POST",audio=True)
    def submit(self,text,voice=None):
        return self._request("/v1/jobs",self._body(text,voice),"POST")
    def job_status(self,id): return self._request(self._job(id))
    def job_audio(self,id): return self._request(self._job(id)+"/audio",audio=True)
    def cancel(self,id): return self._request(self._job(id),method="DELETE")
