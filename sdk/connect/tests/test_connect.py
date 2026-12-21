import http.client
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from urllib.parse import urlsplit,parse_qs

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import connect

class Dummy:
    default="Hải Đăng"
    presets={default:None}
    def status(self):return {"ready":True}
    def list_voices(self):return [{"id":self.default,"name":self.default}]
    def synthesize(self,text,voice):
        from jobs import wav_bytes
        return wav_bytes(b"\x01\x00"*480)

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=connect.ConnectServer(0,Dummy(),"t"*43)
        cls.t=threading.Thread(target=cls.s.serve_forever,daemon=True);cls.t.start()
    @classmethod
    def tearDownClass(cls):cls.s.shutdown();cls.s.server_close();cls.t.join()
    def req(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=5)
        try:
            c.request(method,path,json.dumps(body) if body is not None else None,headers or {})
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def test_pair_one_time(self):
        link=connect.make_link(self.s);url=urlsplit(link)
        self.assertEqual(url.scheme+"://"+url.netloc,connect.PUBLIC_ORIGIN)
        self.assertFalse(url.query)
        code=parse_qs(url.fragment)["pair"][0]
        h={"Origin":connect.PUBLIC_ORIGIN,"Content-Type":"application/json"}
        self.assertEqual(self.req("POST","/v1/pair",{"code":code},{**h,"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.req("POST","/v1/pair",{"code":code},{"Content-Type":"application/json"})[0],403)
        self.assertEqual(self.req("POST","/v1/pair",{"code":code},{**h,"Host":"evil.example"})[0],403)
        status,headers,body=self.req("POST","/v1/pair",{"code":code},h)
        self.assertEqual(status,200);self.assertEqual(headers["Access-Control-Allow-Origin"],connect.PUBLIC_ORIGIN)
        self.assertEqual(json.loads(body)["token"],"t"*43)
        self.assertEqual(self.req("POST","/v1/pair",{"code":code},h)[0],401)
        self.assertEqual(self.req("GET","/v1/status",headers={"Authorization":"Bearer "+"t"*43})[0],200)
    def test_shared_scheduler(self):
        h={"Authorization":"Bearer "+"t"*43,"Content-Type":"application/json"}
        status,_,body=self.req("POST","/v1/jobs",{"text":"Xin chào. "*80},h)
        self.assertEqual(status,202)
        path="/v1/jobs/"+json.loads(body)["id"]
        for _ in range(100):
            status,_,body=self.req("GET",path,headers=h)
            self.assertEqual(status,200)
            if json.loads(body)["state"]=="done":break
            time.sleep(.01)
        status,_,audio=self.req("GET",path+"/audio",headers=h)
        self.assertEqual(status,200)
        self.assertEqual(audio[:4],b"RIFF")
    def test_expiry(self):
        b=connect.Pairing(ttl=-1);self.assertFalse(b.consume(b.issue()))
    def test_preflight(self):
        h={"Origin":connect.PUBLIC_ORIGIN,"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"content-type","Access-Control-Request-Private-Network":"true"}
        status,headers,_=self.req("OPTIONS","/v1/pair",headers=h)
        self.assertEqual(status,204);self.assertEqual(headers["Access-Control-Allow-Private-Network"],"true")
        self.assertEqual(self.req("OPTIONS","/v1/pair",headers={**h,"Origin":"https://evil.example"})[0],403)
    def test_local_mirror(self):
        self.assertEqual(self.req("GET","/")[0],200)
        self.assertEqual(self.req("GET","/site/app.js")[0],200)
        self.assertEqual(self.req("GET","/sdk/web/backbone.js")[0],200)
        self.assertEqual(self.req("GET","/site/sample.wav")[0],200)
        self.assertEqual(self.req("GET","/../connect.py")[0],404)
        link=connect.make_link(self.s,local=True)
        u=urlsplit(link);code=parse_qs(u.fragment)["pair"][0]
        self.assertEqual(self.req("POST","/v1/pair",{"code":code},{"Origin":u.scheme+"://"+u.netloc,"Content-Type":"application/json"})[0],200)
if __name__=="__main__":unittest.main()
