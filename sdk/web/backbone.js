/* Backbone Web SDK v1.0.0-rc.1 | Apache-2.0 */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports) module.exports=api;
  else root.BackboneTTS=api;
})(globalThis,function(){
  "use strict";
  const version="1.0.0-rc.1";
  class BackboneError extends Error {
    constructor(message,status=0,code="SDK_ERROR"){super(message);this.name="BackboneError";this.status=status;this.code=code;}
  }
  function create({endpoint="http://127.0.0.1:8765",token,timeoutMs=180000}={}){
    const base=new URL(endpoint), local=["127.0.0.1","localhost","[::1]"].includes(base.hostname);
    if((base.protocol!=="https:"&&!(local&&base.protocol==="http:"))||base.username||base.password||base.search||base.hash)
      throw new BackboneError("Use HTTPS or HTTP on loopback.");
    if(typeof token!=="string"||!token.trim()) throw new BackboneError("Session token required.");
    if(!Number.isFinite(timeoutMs)||timeoutMs<=0) throw new BackboneError("Invalid timeout.");
    const prefix=base.href.replace(/\/$/,"");
    let active=null,player=null,url=null;
    async function request(path,body,signal,timeout=timeoutMs,method=body===undefined?"GET":"POST"){
      if(!Number.isFinite(timeout)||timeout<=0) throw new BackboneError("Invalid timeout.");
      const controller=new AbortController(),abort=()=>controller.abort();
      if(signal){if(signal.aborted)abort();else signal.addEventListener("abort",abort,{once:true});}
      const timer=setTimeout(abort,timeout);
      try{
        const headers={Authorization:"Bearer "+token};
        if(body!==undefined)headers["Content-Type"]="application/json";
        const response=await fetch(prefix+path,{method,headers,
          body:body===undefined?undefined:JSON.stringify(body),signal:controller.signal,
          redirect:"error",credentials:"omit",cache:"no-store"});
        if(!response.ok){const d=await response.json().catch(()=>({}));
          throw new BackboneError(d.message||"HTTP "+response.status,response.status,d.code||"HTTP_ERROR");}
        if(path!=="/v1/tts"&&!path.endsWith("/audio"))return await response.json();
        if(!/^audio\/wav(?:;|$)/i.test(response.headers.get("Content-Type")||""))throw new BackboneError("Expected WAV.");
        const blob=await response.blob(),h=new Uint8Array(await blob.slice(0,12).arrayBuffer());
        if(blob.size<44||String.fromCharCode(...h.slice(0,4))!=="RIFF"||String.fromCharCode(...h.slice(8,12))!=="WAVE")
          throw new BackboneError("Invalid WAV.");
        return blob;
      }catch(e){
        if(controller.signal.aborted)throw new BackboneError("Request cancelled or timed out.",0,"ABORTED");
        if(e instanceof BackboneError)throw e;
        throw new BackboneError("Cannot reach Backbone. Check runtime, token, origin and browser permissions.",0,"NETWORK_ERROR");
      }finally{clearTimeout(timer);if(signal)signal.removeEventListener("abort",abort);}
    }
    async function ready({signal,timeoutMs:timeout}={}){
      const status=await request("/v1/status",undefined,signal,timeout);
      if(status.api_version!==1||status.ready!==true)
        throw new BackboneError("Incompatible runtime.",0,"INCOMPATIBLE");
      return status;
    }
    async function voices({signal,timeoutMs:timeout}={}){
      const result=await request("/v1/voices",undefined,signal,timeout);
      if(!Array.isArray(result.voices))throw new BackboneError("Invalid voice catalog.");
      return result.voices;
    }
    async function synthesize(text,{voice,signal,timeoutMs:timeout}={}){
      if(typeof text!=="string"||!text.trim()||[...text.trim()].length>240)
        throw new BackboneError("Text must contain 1–240 characters.",0,"INVALID_TEXT");
      if(voice!==undefined&&(typeof voice!=="string"||!voice.trim()))throw new BackboneError("Invalid voice.");
      return request("/v1/tts",{text:text.trim(),...(voice===undefined?{}:{voice})},signal,timeout);
    }
    function jobPath(id){
      if(typeof id!=="string"||!/^[A-Za-z0-9_-]{24}$/.test(id))throw new BackboneError("Invalid job ID.");
      return "/v1/jobs/"+id;
    }
    const capabilities=()=>request("/v1/capabilities");
    const models=()=>request("/v1/models");
    const jobStatus=(id,options={})=>request(jobPath(id),undefined,options.signal,options.timeoutMs);
    const jobAudio=(id,options={})=>request(jobPath(id)+"/audio",undefined,options.signal,options.timeoutMs);
    const cancelJob=(id)=>request(jobPath(id),undefined,undefined,10000,"DELETE");
    async function submit(text,{voice,signal,timeoutMs:timeout}={}){
      if(typeof text!=="string"||!text.trim()||[...text.trim()].length>4800)
        throw new BackboneError("Text must contain 1–4800 characters.",0,"INVALID_TEXT");
      if(voice!==undefined&&(typeof voice!=="string"||!voice.trim()))throw new BackboneError("Invalid voice.");
      return request("/v1/jobs",{text:text.trim(),...(voice===undefined?{}:{voice})},signal,timeout);
    }
    async function synthesizeDocument(text,{voice,signal,timeoutMs:deadline=timeoutMs,onProgress}={}){
      if(!Number.isFinite(deadline)||deadline<=0)throw new BackboneError("Invalid timeout.");
      const started=Date.now();
      const job=await submit(text,{voice,signal,timeoutMs:Math.min(10000,deadline)});
      let complete=false;
      try{
        while(Date.now()-started<deadline&&!signal?.aborted){
          const options={signal,timeoutMs:Math.min(10000,Math.max(1,deadline-(Date.now()-started)))};
          const status=await jobStatus(job.id,options);
          if(onProgress)onProgress(status);
          if(status.state==="done"){const wav=await jobAudio(job.id,options);complete=true;return wav;}
          if(status.state==="failed"||status.state==="cancelled")throw new BackboneError("Job "+status.state,0,"JOB_"+status.state.toUpperCase());
          await new Promise(resolve=>setTimeout(resolve,250));
        }
        throw new BackboneError("Request cancelled or timed out.",0,"ABORTED");
      }finally{
        if(!complete)await cancelJob(job.id).catch(()=>{});
      }
    }
    function stop(){
      if(active){active.abort();active=null;}
      if(player){player.pause();player.removeAttribute("src");player.load();player=null;}
      if(url){URL.revokeObjectURL(url);url=null;}
    }
    async function speak(text,options={}){
      stop();
      if(typeof Audio!=="function")throw new BackboneError("Use synthesize() outside a browser.");
      const controller=active=new AbortController(),cancel=()=>controller.abort();
      if(options.signal){if(options.signal.aborted)cancel();else options.signal.addEventListener("abort",cancel,{once:true});}
      try{
        const blob=await synthesize(text,{...options,signal:controller.signal});
        if(controller.signal.aborted||active!==controller)throw new BackboneError("Cancelled.",0,"ABORTED");
        url=URL.createObjectURL(blob);const audio=player=new Audio(url);
        const end=()=>{if(player===audio)stop();};
        audio.addEventListener("ended",end,{once:true});audio.addEventListener("error",end,{once:true});
        try{await audio.play();}catch(e){end();throw new BackboneError("Playback blocked. Use synthesize() with audio controls.",0,"PLAYBACK_ERROR");}
        return audio;
      }finally{if(options.signal)options.signal.removeEventListener("abort",cancel);if(active===controller)active=null;}
    }
    return Object.freeze({ready,voices,synthesize,speak,stop,capabilities,models,submit,jobStatus,jobAudio,cancelJob,synthesizeDocument});
  }
  return Object.freeze({version,create,BackboneError});
});
