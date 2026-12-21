"""Real loopback HTTP tests using an explicitly synthetic provider; no model claim."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"sdk/python"))
from backbone_voice import Client, BackboneError
from sdk.web.serve import Server, stable_voice_id
from sdk.web.jobs import Scheduler, QueueFull, split_text, wav_bytes, pcm_bytes

TOKEN="t"*43
class Fixture:
    default="Hải Đăng"
    presets={default:None}
    def __init__(self): self.calls=[]
    def status(self):
        return dict(api_version=1,ready=True,engine="synthetic-test-only",runtime="1.0.0-rc.1",
                    model_mode="fixture",model_sha256="0"*64,quality="not_a_model",sample_rate=48000)
    def list_voices(self):
        return [dict(id=self.default,stable_id=stable_voice_id(self.default),name=self.default,language="vi-VN",default=True)]
    def synthesize(self,text,voice):
        self.calls.append((text,voice))
        time.sleep(.03)
        return wav_bytes(b"\x00\x10"*480)

class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine=Fixture()
        cls.server=Server(0,cls.engine,TOKEN,["https://allowed.example","https://another.example"])
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.endpoint=f"http://127.0.0.1:{cls.server.server_port}"
        cls.client=Client(TOKEN,cls.endpoint)
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def request(self,path,method="GET",origin=None,token=TOKEN,body=None):
        headers={"Authorization":"Bearer "+token}
        if origin: headers["Origin"]=origin
        if body is not None: headers["Content-Type"]="application/json"
        req=urllib.request.Request(self.endpoint+path,data=None if body is None else json.dumps(body).encode(),headers=headers,method=method)
        try:
            with urllib.request.urlopen(req,timeout=5) as r:return r.status, r.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    def poll(self,id):
        for _ in range(100):
            state=self.client.job_status(id)
            if state["state"] in {"done","failed","cancelled"}:return state
            time.sleep(.02)
        self.fail("job timeout")
    def test_auth_and_origin(self):
        self.assertEqual(self.request("/v1/status",token="wrong")[0],401)
        self.assertEqual(self.request("/v1/status",origin="https://bad.example")[0],403)
        self.assertEqual(self.request("/v1/status",origin="https://allowed.example")[0],200)
    def test_capabilities_independent_of_engine(self):
        self.assertEqual(self.client.ready()["engine"],"synthetic-test-only")
        self.assertTrue(self.client.capabilities()["jobs"])
        self.assertFalse(self.client.capabilities()["native_tts"])
        self.assertEqual(self.client.models()[0]["sha256"],"0"*64)
    def test_voice_alias_and_legacy(self):
        for voice in [Fixture.default,stable_voice_id(Fixture.default)]:
            self.assertEqual(len(pcm_bytes(self.client.synthesize("Xin chào",voice))),960)
    def test_invalid_voice_text_and_limits(self):
        for body in [{"text":""},{"text":"a"*241},{"text":"xin chào","voice":"unknown"},{"text":"a","extra":1}]:
            self.assertEqual(self.request("/v1/tts","POST",body=body)[0],400)
        self.assertEqual(self.request("/v1/jobs","POST",body={"text":"a"*4801})[0],400)
    def test_long_document(self):
        text="Xin chào Việt Nam. "*50
        j=self.client.submit(text)
        result=self.poll(j["id"])
        self.assertEqual(result["state"],"done")
        self.assertEqual(result["completed"],len(split_text(text)))
        self.assertEqual(len(pcm_bytes(self.client.job_audio(j["id"]))),result["total"]*960)
    def test_owner_isolation(self):
        code,data=self.request("/v1/jobs","POST","https://allowed.example",body={"text":"Xin chào"})
        self.assertEqual(code,202)
        path="/v1/jobs/"+json.loads(data)["id"]
        self.assertEqual(self.request(path,origin="https://another.example")[0],404)
        self.assertEqual(self.request(path,"DELETE","https://another.example")[0],404)
        self.assertEqual(self.request(path,origin="https://allowed.example")[0],200)
    def test_cancel(self):
        j=self.client.submit("Xin chào Việt Nam. "*200)
        self.client.cancel(j["id"])
        self.assertEqual(self.poll(j["id"])["state"],"cancelled")
        with self.assertRaises(BackboneError) as ctx:self.client.job_audio(j["id"])
        self.assertEqual(ctx.exception.status,409)
    def test_js_sdk_integration(self):
        script="""const assert=require('node:assert/strict');const {create}=require('./sdk/web/backbone.js');
        (async()=>{const c=create({endpoint:process.env.BB_TEST_ENDPOINT,token:process.env.BB_TEST_TOKEN});
        assert.equal((await c.ready()).engine,'synthetic-test-only');
        assert.equal((await c.voices()).length,1);
        assert.ok((await c.synthesize('Xin chào')).size>44);
        assert.ok((await c.synthesizeDocument('Xin chào Việt Nam. '.repeat(20))).size>44);
        const j=await c.submit('Xin chào Việt Nam. '.repeat(200));await c.cancelJob(j.id);
        assert.ok(['queued','running','cancelled'].includes((await c.jobStatus(j.id)).state));
        })().catch(e=>{console.error(e);process.exitCode=1});"""
        subprocess.run(["node","-e",script],cwd=ROOT,env={**os.environ,"BB_TEST_ENDPOINT":self.endpoint,"BB_TEST_TOKEN":TOKEN},check=True,timeout=30)

class SchedulerTests(unittest.TestCase):
    def test_segment_integrity(self):
        text="Xin chào. "+("ố"*600)+"\nViệt Nam!"
        parts=split_text(text)
        self.assertTrue(all(0<len(p)<=240 for p in parts))
        self.assertEqual("".join("".join(parts).split()),"".join(text.split()))
    def test_malformed_audio_rejected(self):
        class Invalid:
            def synthesize(self,t,v):return b"RIFF"+bytes(4)+b"WAVE"+bytes(32)
        sched=Scheduler(Invalid(),capacity=1)
        try:
            key=sched.submit("owner","Test","voice")
            self.assertTrue(sched.wait(key,"owner",2))
            self.assertEqual(sched.status(key,"owner")["state"],"failed")
            self.assertIsNone(sched.audio(key,"owner"))
        finally:sched.close()
    def test_capacity(self):
        event=threading.Event()
        class Slow:
            def synthesize(self,t,v):
                event.wait(2);return wav_bytes(b"\x01\x00"*10)
        sched=Scheduler(Slow(),capacity=1)
        try:
            j=sched.submit("owner","A","v")
            with self.assertRaises(QueueFull):sched.submit("owner","B","v")
            sched.cancel(j,"owner");event.set();self.assertTrue(sched.wait(j,"owner",2))
            self.assertEqual(sched.status(j,"owner")["state"],"cancelled")
        finally:event.set();sched.close()

if __name__=="__main__":unittest.main()
