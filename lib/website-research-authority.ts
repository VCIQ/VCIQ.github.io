/** Independent live-authority challenge contract. Never accept a proof for
 * another browser request, cached envelope, release, or journal checkpoint. */
import {websiteResearchHash} from "./website-research-links";
import type {WebsiteResearchDeploymentPin,WebsiteResearchRenewalFloor} from "./website-research-release";
const HEX=/^[a-f0-9]{64}$/u,KEY=/^[A-Za-z0-9_-]{1,80}$/u;
export type WebsiteResearchAuthorityConfig={endpoint:string;keyId:string;rawPublicKeyHex:string};
export type WebsiteResearchAuthorityBinding={releaseHash:string;ledgerHead:string;sequence:number;receiptHash:string;envelopeHash:string};
export type WebsiteResearchAuthorityChallenge=WebsiteResearchAuthorityBinding&{nonce:string};
export type WebsiteResearchAuthorityProof=WebsiteResearchAuthorityChallenge&{schemaVersion:1;source:"website-research-authority-proof";keyId:string;generation:number;generatedAt:string;validUntil:string};
function exact(v:unknown,keys:string[]):Record<string,unknown>{
 if(!v||typeof v!=="object"||Array.isArray(v)||Object.keys(v).sort().join("|")!==keys.sort().join("|"))throw Error("website_authority_fields");
 return v as Record<string,unknown>;
}
function hex(v:unknown,length:number):Uint8Array<ArrayBuffer>{
 if(typeof v!=="string"||v.length!==2*length||!(/^[0-9a-f]+$/u.test(v)))throw Error("website_authority_hex");
 return Uint8Array.from(v.match(/../gu)!,x=>Number.parseInt(x,16));
}
const encode=(b:Uint8Array)=>Array.from(b,x=>x.toString(16).padStart(2,"0")).join("");
function timestamp(v:unknown):number{
 if(typeof v!=="string")throw Error("website_authority_time");
 const n=Date.parse(v);if(!Number.isFinite(n)||new Date(n).toISOString()!==v)throw Error("website_authority_time");return n;
}
export function validateWebsiteResearchAuthorityConfig(config:WebsiteResearchAuthorityConfig){
 const u=new URL(config.endpoint);
 if(u.protocol!=="https:"||u.href!==config.endpoint||u.username||u.password||u.port||u.search||u.hash||u.pathname==="/"||!KEY.test(config.keyId)||!HEX.test(config.rawPublicKeyHex))throw Error("website_authority_config");
}
export async function websiteResearchAuthorityBinding(pin:WebsiteResearchDeploymentPin,checked:WebsiteResearchRenewalFloor,rawEnvelope:Uint8Array):Promise<WebsiteResearchAuthorityBinding>{
 if(!HEX.test(pin.releaseHash)||!HEX.test(pin.ledgerHead)||!HEX.test(checked.receiptHash)||!Number.isSafeInteger(checked.sequence)||checked.sequence<1||rawEnvelope.byteLength===0||rawEnvelope.byteLength>64*1024)throw Error("website_authority_binding");
 return {releaseHash:pin.releaseHash,ledgerHead:pin.ledgerHead,sequence:checked.sequence,receiptHash:checked.receiptHash,envelopeHash:encode(new Uint8Array(await crypto.subtle.digest("SHA-256",Uint8Array.from(rawEnvelope))))};
}
export function newWebsiteResearchAuthorityChallenge(binding:WebsiteResearchAuthorityBinding):WebsiteResearchAuthorityChallenge{
 return {...binding,nonce:encode(crypto.getRandomValues(new Uint8Array(32)))};
}
export async function websiteResearchAuthoritySigningBytes(proof:WebsiteResearchAuthorityProof){
 return new TextEncoder().encode("vciq-website-authority-proof-v1:"+await websiteResearchHash(proof));
}
export async function verifyWebsiteResearchAuthorityProof(value:unknown,challenge:WebsiteResearchAuthorityChallenge,config:WebsiteResearchAuthorityConfig,startedAt:number,now:number,receiptUntil:number){
 validateWebsiteResearchAuthorityConfig(config);
 const envelope=exact(value,["proof","signatureHex"]);
 const r=exact(envelope.proof,["schemaVersion","source","keyId","nonce","releaseHash","ledgerHead","generation","sequence","receiptHash","envelopeHash","generatedAt","validUntil"]);
 if(r.schemaVersion!==1||r.source!=="website-research-authority-proof"||r.keyId!==config.keyId||!Number.isSafeInteger(r.generation)||Number(r.generation)<1||!Number.isSafeInteger(r.sequence)||Number(r.sequence)<1)throw Error("website_authority_scope");
 for(const k of ["nonce","releaseHash","ledgerHead","receiptHash","envelopeHash"] as const){if(typeof r[k]!=="string"||!HEX.test(r[k])||r[k]!==challenge[k])throw Error("website_authority_challenge");}
 if(r.sequence!==challenge.sequence)throw Error("website_authority_challenge");
 const issued=timestamp(r.generatedAt),until=timestamp(r.validUntil);
 if(![startedAt,now,receiptUntil].every(Number.isFinite)||startedAt>now||issued<startedAt||issued>now||until<=now||until<=issued||until-issued>30_000||until>receiptUntil)throw Error("website_authority_expired");
 const key=await crypto.subtle.importKey("raw",hex(config.rawPublicKeyHex,32),{name:"Ed25519"},false,["verify"]);
 if(!await crypto.subtle.verify({name:"Ed25519"},key,hex(envelope.signatureHex,64),await websiteResearchAuthoritySigningBytes(r as unknown as WebsiteResearchAuthorityProof)))throw Error("website_authority_signature");
 return {expiresAt:until,generation:r.generation as number};
}

/** Independently reviewed context pin, on the same origin as the fixed proof route. */
export function validateWebsiteResearchContextEndpoint(endpoint:string,config:WebsiteResearchAuthorityConfig){
 validateWebsiteResearchAuthorityConfig(config);
 const u=new URL(endpoint),proof=new URL(config.endpoint);
 if(u.protocol!=="https:"||u.href!==endpoint||u.username||u.password||u.port||u.search||u.hash||endpoint.includes("#")||endpoint.includes("?")||config.endpoint.includes("#")||config.endpoint.includes("?")||proof.pathname!=="/v1/website-research-authority/proof"||u.origin!==proof.origin||u.pathname!=="/v1/website-research-authority/context")throw Error("website_context_endpoint");
}
