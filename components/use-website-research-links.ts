"use client";
import {useEffect,useRef,useState} from "react";
import {currentWebsiteResearchDeploymentPin} from "@/lib/website-research-deployment";
import type {WebsiteResearchVisibleRow,WebsiteResearchRenewalFloor} from "@/lib/website-research-release";
const EMPTY:WebsiteResearchVisibleRow[]=[];
// Visibility can change while awaiting network/crypto work. Re-read it through
// a function rather than relying on control-flow narrowing across the await.
const pageVisible=()=>document.visibilityState!=="hidden";
async function bounded(path:string,limit:number,signal:AbortSignal){
 const response=await fetch(path,{cache:"no-store",redirect:"error",signal});
 if(!response.ok||!response.body||Number(response.headers.get("content-length")??0)>limit)throw Error("website_release_read");
 const reader=response.body.getReader(),chunks:Uint8Array[]=[];let size=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>limit){await reader.cancel();throw Error("website_release_size");}chunks.push(value);}}finally{reader.releaseLock();}
 const out=new Uint8Array(size);let i=0;for(const chunk of chunks){out.set(chunk,i);i+=chunk.length;}return out;
}
export function useWebsiteResearchLinks(active:boolean,tracks:readonly string[],nowMs:number|null){
 const [rows,setRows]=useState<WebsiteResearchVisibleRow[]>(EMPTY);
 const floor=useRef<{releaseHash:string;value:WebsiteResearchRenewalFloor}|null>(null);
 const pin=currentWebsiteResearchDeploymentPin();
 const releaseHash=pin?.releaseHash,ledgerHead=pin?.ledgerHead;
 const keyId=pin?.renewalKey?.id,rawPublicKeyHex=pin?.renewalKey?.rawPublicKeyHex;
 useEffect(()=>{
   if(!active||!releaseHash||!ledgerHead)return;
   const abort=new AbortController();let inFlight=false;
   const clear=()=>setRows(EMPTY);
   const refresh=async()=>{
     if(inFlight||abort.signal.aborted||!pageVisible())return;
     inFlight=true;clear();const request=new AbortController();
     const cancel=()=>request.abort();abort.signal.addEventListener("abort",cancel,{once:true});
     const timeout=window.setTimeout(cancel,15000);
     try{
       const [lib,raw,archive,automatic,reviewed,renewalRaw]=await Promise.all([
         import("@/lib/website-research-release"),
         bounded("/data/website-research-links.json",2*1024*1024,request.signal),
         bounded("/data/articles.json",8*1024*1024,request.signal),
         bounded("/data/automatic-rss.json",2*1024*1024,request.signal),
         bounded("/data/reviewed-rss.json",2*1024*1024,request.signal),
         keyId&&rawPublicKeyHex?bounded("/data/website-research-context.json",64*1024,request.signal):Promise.resolve(null),
       ]);
       const release=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
       const currentPin={releaseHash,ledgerHead,...(keyId&&rawPublicKeyHex?{renewalKey:{id:keyId,rawPublicKeyHex}}:{})};
       const receipt=renewalRaw?JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(renewalRaw)):undefined;
       const previous=floor.current?.releaseHash===releaseHash?floor.current.value:undefined;
       const at=Date.now();
       const next=await lib.verifyWebsiteResearchDeployment(release,currentPin,{archive,automatic,reviewed},tracks,at,receipt,previous);
       const checked=receipt?await lib.verifyWebsiteResearchRenewal(receipt,currentPin,release,at,previous):null;
       if(!abort.signal.aborted&&!request.signal.aborted&&pageVisible()){
         if(checked)floor.current={releaseHash,value:{sequence:checked.receipt.sequence,receiptHash:checked.receiptHash}};
         setRows(next);
       }
     }catch{if(!abort.signal.aborted)clear();}
     finally{window.clearTimeout(timeout);abort.signal.removeEventListener("abort",cancel);inFlight=false;}
   };
   const resume=()=>{clear();void refresh();};
   const visibility=()=>{clear();if(pageVisible())void refresh();};
   void refresh();const timer=window.setInterval(()=>void refresh(),60_000);
   window.addEventListener("focus",resume);document.addEventListener("visibilitychange",visibility);
   return()=>{abort.abort();window.clearInterval(timer);window.removeEventListener("focus",resume);document.removeEventListener("visibilitychange",visibility);};
 },[active,tracks,releaseHash,ledgerHead,keyId,rawPublicKeyHex]);
 // Default-disabled route makes no network request and never displays a seed.
 if(!active||!pin||nowMs===null||rows.length===0)return EMPTY;
 return rows.filter(x=>nowMs<x.expiresAt&&tracks.includes(x.event.sector));
}
