// Exercise the real running service via the published JavaScript SDK.
const assert=require("node:assert/strict"),fs=require("node:fs");
const {create}=require("../backbone.js");
(async()=>{
 const sdk=create({token:process.env.BACKBONE_WEB_TOKEN,timeoutMs:180000});
 const status=await sdk.ready(),voices=await sdk.voices();
 assert.equal(status.model_mode,"backbone-t5");assert.ok(voices.length>0);
 const audio=await sdk.synthesize("Xin chào, đây là thử nghiệm giọng đọc tiếng Việt.",{voice:"Hải Đăng"});
 const b=Buffer.from(await audio.arrayBuffer());
 assert.equal(b.readUInt16LE(22),1);assert.equal(b.readUInt32LE(24),48000);assert.equal(b.readUInt16LE(34),16);
 assert.ok(b.length>9600);let peak=0;for(let i=44;i+1<b.length;i+=2)peak=Math.max(peak,Math.abs(b.readInt16LE(i)));assert.ok(peak>10);
 const report={status:"PASS waveform smoke only",engine:status.engine,pack:status.model_sha256,voices:voices.length,sample_rate:48000,seconds:(b.length-44)/96000,bytes:b.length,peak_pcm16:peak,quality:"not certified"};
 fs.writeFileSync("web-smoke.json",JSON.stringify(report,null,2)+"\n");fs.writeFileSync("web-smoke.wav",b);console.log(report);
})().catch(e=>{console.error(e);process.exit(1);});
