import http.client,json,sys,threading,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import serve
TOKEN="a"*32
ORIGIN="https://dev.example"
class Fake:
    default="Hải Đăng";presets={default:None}
    def status(self):return {"ready":True}
    def list_voices(self):return [{"id":self.default}]
    def synthesize(self,text,voice):
        # Actual PCM16 WAV fixture: the RC scheduler deliberately rejects malformed RIFF headers.
        from jobs import wav_bytes
        return wav_bytes(b"\x01\x00"*480)
class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=serve.Server(0,Fake(),TOKEN,[ORIGIN])
        cls.thread=threading.Thread(target=cls.s.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.s.shutdown();cls.s.server_close();cls.thread.join()
    def req(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=10)
        try:
            c.request(method,path,body,headers or {});r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def test_security(self):
        self.assertEqual(self.req("GET","/v1/status")[0],401)
        h={"Authorization":"Bearer "+TOKEN}
        self.assertEqual(self.req("GET","/v1/status",headers={**h,"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.req("GET","/v1/status",headers={**h,"Host":"evil.example"})[0],403)
        self.assertEqual(self.req("GET","/v1/status",headers={**h,"Origin":"null"})[0],403)
    def test_allowed(self):
        s,h,b=self.req("GET","/v1/voices",headers={"Origin":ORIGIN,"Authorization":"Bearer "+TOKEN})
        self.assertEqual(s,200);self.assertEqual(h["Access-Control-Allow-Origin"],ORIGIN);self.assertEqual(json.loads(b)["voices"][0]["id"],"Hải Đăng")
    def test_preflight(self):
        h={"Origin":ORIGIN,"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"authorization, content-type","Access-Control-Request-Private-Network":"true"}
        s,headers,_=self.req("OPTIONS","/v1/tts",headers=h)
        self.assertEqual(s,204);self.assertEqual(headers["Access-Control-Allow-Private-Network"],"true")
        self.assertEqual(self.req("OPTIONS","/v1/tts",headers={**h,"Origin":"https://evil.example"})[0],403)
    def test_tts(self):
        h={"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json"}
        s,headers,data=self.req("POST","/v1/tts",json.dumps({"text":"Xin chào"}),h)
        self.assertEqual(s,200);self.assertEqual(headers["Content-Type"],"audio/wav");self.assertTrue(data.startswith(b"RIFF"))
        for d in [{"text":"x"*241},{"text":"Xin chào","voice":"no"},{"text":"Xin chào","ref_audio":"x"}]:
            self.assertEqual(self.req("POST","/v1/tts",json.dumps(d),h)[0],400)
        self.assertEqual(self.req("POST","/v1/tts","x"*16385,h)[0],413)
    def test_static(self):
        self.assertEqual(self.req("GET","/")[0],200);self.assertEqual(self.req("GET","/backbone.js")[0],200)
        self.assertEqual(self.req("GET","/../serve.py")[0],404)
        for o in ["*","null","http://example.com","https://dev.example/"]:
            with self.assertRaises(ValueError):serve.validate_origin(o)
if __name__=="__main__":unittest.main()
