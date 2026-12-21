const {test,before,after}=require("node:test"),assert=require("node:assert/strict"),http=require("node:http");
const api=require("../backbone.js");
let server,base,client;
const wav=Buffer.alloc(46);wav.write("RIFF",0);wav.write("WAVE",8);
before(async()=>{
 server=http.createServer((req,res)=>{
   if(req.headers.authorization!=="Bearer token"){res.writeHead(401,{"Content-Type":"application/json"});return res.end('{"code":"UNAUTHORIZED"}');}
   if(req.url==="/v1/status")return res.end('{"api_version":1,"ready":true,"engine":"backbone-onnx-compat"}');
   if(req.url==="/v1/voices")return res.end('{"voices":[{"id":"Hải Đăng"}]}');
   let body="";req.on("data",d=>body+=d);req.on("end",()=>{
     const d=JSON.parse(body);
     if(d.text==="slow")return setTimeout(()=>res.end(),200);
     if(d.voice==="invalid"){res.writeHead(400,{"Content-Type":"application/json"});return res.end('{"code":"INVALID_VOICE"}');}
     res.writeHead(200,{"Content-Type":"audio/wav"});res.end(wav);
   });
 });
 await new Promise(r=>server.listen(0,"127.0.0.1",r));base="http://127.0.0.1:"+server.address().port;client=api.create({endpoint:base,token:"token"});
});
after(async()=>{server.closeAllConnections();await new Promise(r=>server.close(r));});
test("classic/ES module",async()=>assert.equal((await import("../backbone.mjs")).version,api.version));
test("endpoint and token security",()=>{assert.throws(()=>api.create({endpoint:"http://example.com",token:"token"}));assert.throws(()=>api.create({endpoint:base}));});
test("status/UTF8 voices",async()=>{assert.equal((await client.ready()).ready,true);assert.equal((await client.voices())[0].id,"Hải Đăng");});
test("WAV and text limit",async()=>{assert.equal((await client.synthesize("Xin chào")).size,46);await assert.rejects(client.synthesize("x".repeat(241)),e=>e.code==="INVALID_TEXT");});
test("API errors",async()=>{await assert.rejects(client.synthesize("Xin chào",{voice:"invalid"}),e=>e.status===400);await assert.rejects(api.create({endpoint:base,token:"bad"}).ready(),e=>e.status===401);});
test("abort and timeout",async()=>{const c=new AbortController();c.abort();await assert.rejects(client.synthesize("slow",{signal:c.signal}),e=>e.code==="ABORTED");await assert.rejects(client.synthesize("slow",{timeoutMs:20}),e=>e.code==="ABORTED");});
