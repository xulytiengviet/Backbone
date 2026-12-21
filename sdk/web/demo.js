"use strict";
const $=id=>document.getElementById(id),status=t=>{$("status").textContent=t;};
let client,pending,url,jobs=false,maxChars=4800;
function clearAudio(){ $("audio").pause();$("audio").removeAttribute("src");$("audio").load();if(url)URL.revokeObjectURL(url);url=null;$("download").disabled=true; }
$("text").oninput=()=>{$("count").textContent=[...$("text").value].length+"/"+maxChars;};$("text").oninput();
$("connect").onclick=async()=>{
  client?.stop();client=null;clearAudio();
  $("connect").disabled=$("voice").disabled=$("generate").disabled=true;
  try{
    const c=BackboneTTS.create({endpoint:location.origin,token:$("token").value.trim()});
    status("Kiểm tra dịch vụ...");
    const info=await c.ready(),voices=await c.voices();
    $("voice").replaceChildren(...voices.map(v=>new Option(v.name,v.id,v.default,v.default)));
    const caps=await c.capabilities().catch(()=>null);jobs=caps?.jobs===true;maxChars=jobs?caps.max_document_chars:info.max_text_chars; $("text").maxLength=maxChars; $("text").oninput();client=c;$("token").value="";$("voice").disabled=$("generate").disabled=false;
    status("Đã kết nối · "+info.model_mode+" · "+info.sample_rate+" Hz · thử nghiệm");
  }catch(e){status(e.message);}finally{$("connect").disabled=false;}
};
$("generate").onclick=async()=>{
  if(!client||pending)return;clearAudio();const task=pending=new AbortController();
  $("generate").disabled=$("connect").disabled=true;$("cancel").disabled=false;status("Đang tổng hợp...");
  try{
    const method=jobs?client.synthesizeDocument:client.synthesize;const blob=await method($("text").value,{voice:$("voice").value,signal:task.signal});
    if(task.signal.aborted)return;
    url=URL.createObjectURL(blob);$("audio").src=url;$("download").disabled=false;
    status("Đã tạo WAV · "+Math.round(blob.size/1024)+" KB. Nhấn Play để nghe.");
  }catch(e){status(e.message);}finally{pending=null;$("generate").disabled=$("connect").disabled=false;$("cancel").disabled=true;}
};
$("cancel").onclick=()=>pending?.abort();
$("download").onclick=()=>{if(url){const a=document.createElement("a");a.href=url;a.download="backbone.wav";a.click();}};
window.addEventListener("pagehide",()=>{pending?.abort();client?.stop();if(url)URL.revokeObjectURL(url);});
