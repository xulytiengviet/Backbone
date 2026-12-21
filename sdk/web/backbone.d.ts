export interface Voice {id:string; stable_id?:string; name:string; language:string; default:boolean; kind?:string; sample_rate?:number; quality?:string}
export interface Job {id:string; state:"queued"|"running"|"done"|"failed"|"cancelled"; completed?:number; total?:number}
export interface Options {voice?:string; signal?:AbortSignal; timeoutMs?:number}
export interface Client {
  ready(options?:Options):Promise<{api_version:1; ready:true; engine:string; runtime:string; sample_rate:number}>;
  voices(options?:Options):Promise<Voice[]>;
  capabilities():Promise<Record<string,unknown>>;
  models():Promise<{models:Record<string,unknown>[]}>;
  synthesize(text:string,options?:Options):Promise<Blob>;
  synthesizeDocument(text:string,options?:Options & {onProgress?:(job:Job)=>void}):Promise<Blob>;
  submit(text:string,options?:Options):Promise<Job>;
  jobStatus(id:string,options?:Options):Promise<Job>;
  jobAudio(id:string,options?:Options):Promise<Blob>;
  cancelJob(id:string):Promise<Job>;
  speak(text:string,options?:Options):Promise<HTMLAudioElement>;
  stop():void;
}
export function create(options:{endpoint?:string; token:string; timeoutMs?:number}):Client;
export const version:string;
export class BackboneError extends Error {status:number; code:string}
declare const BackboneTTS:{create:typeof create;version:string;BackboneError:typeof BackboneError};
export default BackboneTTS;
