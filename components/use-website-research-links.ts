"use client";
import {useEffect,useRef,useState} from "react";
import {currentWebsiteResearchDeploymentPin,currentWebsiteResearchAuthority,currentWebsiteResearchContextEndpoint} from "@/lib/website-research-deployment";
import type {WebsiteResearchVisibleRow,WebsiteResearchRenewalFloor} from "@/lib/website-research-release";
import type {WebsiteResearchAuthorityBinding} from "@/lib/website-research-authority";
const EMPTY:WebsiteResearchVisibleRow[]=[];
const pageVisible=()=>document.visibilityState!=="hidden";
async function bounded(path:string,limit:number,signal:AbortSignal,body?:string){
 const response=await fetch(path,{cache:"no-store",redirect:"error",credentials:"omit",referrerPolicy:"no-referrer",mode:"cors",signal,...(body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body})});
 if(!response.ok||!response.body||Number(response.headers.get("content-length")??0)>limit)throw Error("website_release_read");
 const reader=response.body.getReader(),chunks:Uint8Array[]=[];let size=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>limit){await reader.cancel();throw Error("website_release_size");}chunks.push(value);}}finally{reader.releaseLock();}
 const out=new Uint8Array(size);let i=0;for(const chunk of chunks){out.set(chunk,i);i+=chunk.length;}return out;
}
const decode=(raw:Uint8Array)=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
export function useWebsiteResearchLinks(active:boolean,tracks:readonly string[],nowMs:number|null){
 const [rows,setRows]=useState<WebsiteResearchVisibleRow[]>(EMPTY);
 const floor=useRef<{releaseHash:string;value:WebsiteResearchRenewalFloor}|null>(null);
 const pin=currentWebsiteResearchDeploymentPin(),authority=currentWebsiteResearchAuthority();
 const contextEndpoint=currentWebsiteResearchContextEndpoint();
 const releaseHash=pin?.releaseHash,ledgerHead=pin?.ledgerHead;
 const keyId=pin?.renewalKey?.id,rawPublicKeyHex=pin?.renewalKey?.rawPublicKeyHex;
 const authorityEndpoint=authority?.endpoint,authorityKeyId=authority?.keyId,authorityKey=authority?.rawPublicKeyHex;
 useEffect(()=>{
   if(!active||!releaseHash||!ledgerHead)return;
   if(!keyId||!rawPublicKeyHex||!authorityEndpoint||!authorityKeyId||!authorityKey||!contextEndpoint)return;
   const config={endpoint:authorityEndpoint,keyId:authorityKeyId,rawPublicKeyHex:authorityKey};
   const currentPin={releaseHash,ledgerHead,renewalKey:{id:keyId,rawPublicKeyHex}};
   const abort=new AbortController();
   let inFlight=false,deadlineTimer:number|undefined,epoch=0;
   let cached:{rows:WebsiteResearchVisibleRow[];binding:WebsiteResearchAuthorityBinding;receiptUntil:number}|null=null;
   const clear=()=>{if(deadlineTimer!==undefined)window.clearTimeout(deadlineTimer);deadlineTimer=undefined;setRows(EMPTY);};
   const invalidate=()=>{epoch+=1;cached=null;clear();};
   const show=(next:WebsiteResearchVisibleRow[],until:number)=>{
     if(deadlineTimer!==undefined)window.clearTimeout(deadlineTimer);
     const at=Date.now();
     const live=next.map(r=>({...r,expiresAt:Math.min(r.expiresAt,until)})).filter(r=>r.expiresAt>at);
     setRows(live.length?live:EMPTY);
     if(live.length)deadlineTimer=window.setTimeout(clear,Math.max(0,Math.min(...live.map(r=>r.expiresAt))-at));
   };
   const prove=async(binding:WebsiteResearchAuthorityBinding,receiptUntil:number,signal:AbortSignal)=>{
     const lib=await import("@/lib/website-research-authority");
     lib.validateWebsiteResearchAuthorityConfig(config);
     const challenge=lib.newWebsiteResearchAuthorityChallenge(binding),started=Date.now();
     const raw=await bounded(config.endpoint,16*1024,signal,JSON.stringify(challenge));
     return lib.verifyWebsiteResearchAuthorityProof(decode(raw),challenge,config,started,Date.now(),receiptUntil);
   };
   const run=async(full:boolean)=>{
     if(inFlight||abort.signal.aborted||!pageVisible()||(!full&&!cached))return;
     inFlight=true;const startedEpoch=epoch;
     const request=new AbortController(),cancel=()=>request.abort();
     abort.signal.addEventListener("abort",cancel,{once:true});
     const timeout=window.setTimeout(cancel,15000);
     try{
       if(full){
         // Heavy reads occur at the ordinary minute cadence, not every proof poll.
         clear();cached=null;
         const proofLib=await import("@/lib/website-research-authority");
         proofLib.validateWebsiteResearchContextEndpoint(contextEndpoint,config);
         const [lib,raw,archive,automatic,reviewed,renewalRaw]=await Promise.all([
           import("@/lib/website-research-release"),
           bounded("/data/website-research-links.json",2*1024*1024,request.signal),
           bounded("/data/articles.json",8*1024*1024,request.signal),
           bounded("/data/automatic-rss.json",2*1024*1024,request.signal),
           bounded("/data/reviewed-rss.json",2*1024*1024,request.signal),
           bounded(contextEndpoint,64*1024,request.signal)
         ]);
         const release=decode(raw),receipt=decode(renewalRaw);
         const previous=floor.current?.releaseHash===releaseHash?floor.current.value:undefined;
         const at=Date.now(),next=await lib.verifyWebsiteResearchDeployment(release,currentPin,{archive,automatic,reviewed},tracks,at,receipt,previous);
         const checked=await lib.verifyWebsiteResearchRenewal(receipt,currentPin,release,at,previous);
         const binding=await proofLib.websiteResearchAuthorityBinding(currentPin,{sequence:checked.receipt.sequence,receiptHash:checked.receiptHash},renewalRaw);
         const proof=await prove(binding,checked.expiresAt,request.signal);
         if(!abort.signal.aborted&&!request.signal.aborted&&pageVisible()&&startedEpoch===epoch){
           floor.current={releaseHash,value:{sequence:checked.receipt.sequence,receiptHash:checked.receiptHash}};
           cached={rows:next,binding,receiptUntil:checked.expiresAt};show(next,proof.expiresAt);
         }
       }else{
         const prior=cached!;
         const proof=await prove(prior.binding,prior.receiptUntil,request.signal);
         if(!abort.signal.aborted&&!request.signal.aborted&&pageVisible()&&startedEpoch===epoch&&cached===prior)show(prior.rows,proof.expiresAt);
       }
     }catch{if(!abort.signal.aborted)invalidate();}
     finally{window.clearTimeout(timeout);abort.signal.removeEventListener("abort",cancel);inFlight=false;}
   };
   const resume=()=>{invalidate();void run(true);};
   const visibility=()=>{invalidate();if(pageVisible())void run(true);};
   void run(true);
   const timer=window.setInterval(()=>void run(true),60_000);
   const proofTimer=window.setInterval(()=>void run(false),20_000);
   window.addEventListener("focus",resume);document.addEventListener("visibilitychange",visibility);
   return()=>{abort.abort();if(deadlineTimer!==undefined)window.clearTimeout(deadlineTimer);window.clearInterval(timer);window.clearInterval(proofTimer);window.removeEventListener("focus",resume);document.removeEventListener("visibilitychange",visibility);};
 },[active,tracks,releaseHash,ledgerHead,keyId,rawPublicKeyHex,authorityEndpoint,authorityKeyId,authorityKey,contextEndpoint]);
 if(!active||!pin||!authority||!contextEndpoint||nowMs===null||rows.length===0)return EMPTY;
 return rows.filter(x=>nowMs<x.expiresAt&&tracks.includes(x.event.sector));
}
