/**
 * Private signed journal and release staging for website research links.
 * Node-only. No publisher network requests, secrets, Git writes or production
 * credentials. The operator config and checkpoint must be independently trusted.
 */
import {createPublicKey,verify as verifySignature} from "node:crypto";
import {WEBSITE_RESEARCH_SOURCE,websiteResearchHash,websiteResearchId,verifyWebsiteResearchFeed,type ResearchFeed,type ResearchItem,type WebsiteResearchApproval,type WebsiteResearchTrust} from "./website-research-links";

const HASH=/^[a-f0-9]{64}$/u;
const KEY=/^[A-Za-z0-9_-]{1,80}$/u;
const ID=/^website-research-[a-f0-9]{24}$/u;
const MAX_COMMANDS=1000;
const SCOPE="website-research-link-journal-v1";
export const GENESIS="0".repeat(64);
export type OperatorConfig={
 schemaVersion:1; enabled:boolean; ledgerId:string; qualityPolicyVersion:string;
 keys:Readonly<Record<string,string>>; allowedOrigins:readonly string[];
};
type CommandBase={schemaVersion:1; ledgerId:string; keyId:string; sequence:number; previousHash:string; issuedAt:string; expectedRevision:number; id:string};
type ApprovalEvidence={permissionEvidenceHash:string; qualityEvidenceHash:string; dedupEvidenceHash:string; sourceTitleHash:string; checkedAt:string; expiresAt:string; qualityPolicyVersion:string; importance:number; qualityScore:number; useScope:"public-link-only"; automaticCollectionAuthorized:false};
export type ApproveCommand=CommandBase&{action:"approve"; item:Omit<ResearchItem,"id"|"revision">; evidence:ApprovalEvidence};
export type WithdrawCommand=CommandBase&{action:"withdraw"; reasonHash:string};
export type ResearchCommand=ApproveCommand|WithdrawCommand;
export type SignedCommand={command:ResearchCommand; signature:string};
type Journal={schemaVersion:1;ledgerId:string;entries:SignedCommand[]};
type LedgerRow={item:ResearchItem;approval:WebsiteResearchApproval};
type Replay={journal:Journal;head:string;lastIssuedAt:string;active:Map<string,LedgerRow>;withdrawals:Map<string,{id:string;revision:number;withdrawn:true;href:string}>};

function exact(v:unknown,keys:string[]):Record<string,unknown>{
 if(!v||typeof v!=="object"||Array.isArray(v)||Object.keys(v).sort().join("|")!==keys.sort().join("|"))throw Error("research_writer_fields");
 return v as Record<string,unknown>;
}
function stamp(v:unknown):number{
 if(typeof v!=="string")throw Error("research_writer_time");
 const n=Date.parse(v);if(!Number.isFinite(n)||new Date(n).toISOString()!==v)throw Error("research_writer_time");return n;
}
function hash(v:unknown):v is string{return typeof v==="string"&&HASH.test(v);}
function validScore(v:unknown):v is number{return typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=100;}
function configGate(c:OperatorConfig){
 exact(c,["schemaVersion","enabled","ledgerId","qualityPolicyVersion","keys","allowedOrigins"]);
 if(c.schemaVersion!==1||c.enabled!==true||!KEY.test(c.ledgerId)||!KEY.test(c.qualityPolicyVersion)||!c.keys||typeof c.keys!=="object"||Array.isArray(c.keys)||Object.keys(c.keys).length<1||Object.keys(c.keys).length>20||!Array.isArray(c.allowedOrigins)||c.allowedOrigins.length>100)throw Error("research_writer_disabled_or_config");
 for(const [id,pem] of Object.entries(c.keys)){if(!KEY.test(id)||typeof pem!=="string"||pem.length>4096||!pem.startsWith("-----BEGIN PUBLIC KEY-----")||createPublicKey(pem).asymmetricKeyType!=="ed25519")throw Error("research_writer_key");}
 for(const origin of c.allowedOrigins){const u=new URL(origin);if(u.protocol!=="https:"||u.origin!==origin||u.username||u.password||u.port||u.hostname==="mp.weixin.qq.com"||u.hostname.endsWith(".weixin.qq.com"))throw Error("research_writer_origin");}
}
export function emptyWebsiteResearchJournal(config:OperatorConfig):Journal{
 configGate(config);return {schemaVersion:1,ledgerId:config.ledgerId,entries:[]};
}
export async function commandSigningBytes(command:ResearchCommand):Promise<Buffer>{
 // Domain-separated stable digest: identical semantic command has one signing payload.
 return Buffer.from(SCOPE+":"+await websiteResearchHash(command),"utf8");
}
async function authenticate(entry:SignedCommand,config:OperatorConfig,state:Replay,now:number){
 exact(entry,["command","signature"]);
 const c=entry.command;
 const common=["schemaVersion","ledgerId","keyId","sequence","previousHash","issuedAt","expectedRevision","id","action"];
 if(c?.action==="approve")exact(c,[...common,"item","evidence"]);else if(c?.action==="withdraw")exact(c,[...common,"reasonHash"]);else throw Error("research_writer_action");
 if(c.schemaVersion!==1||c.ledgerId!==config.ledgerId||!KEY.test(c.keyId)||!Object.hasOwn(config.keys,c.keyId)||!ID.test(c.id)||!Number.isInteger(c.sequence)||c.sequence!==state.journal.entries.length+1||c.previousHash!==state.head||!Number.isInteger(c.expectedRevision)||c.expectedRevision<0||c.expectedRevision>=2147483647)throw Error("research_writer_conflict");
 const issued=stamp(c.issuedAt);
 if(issued>now||(state.lastIssuedAt&&issued<=stamp(state.lastIssuedAt)))throw Error("research_writer_order");
 if(typeof entry.signature!=="string"||!/^[A-Za-z0-9_-]{86}$/u.test(entry.signature))throw Error("research_writer_signature");
 const sig=Buffer.from(entry.signature,"base64url");
 if(sig.length!==64||sig.toString("base64url")!==entry.signature||!verifySignature(null,await commandSigningBytes(c),createPublicKey(config.keys[c.keyId]),sig))throw Error("research_writer_signature");
}
function freshPublicationDay(day:string,now:number){
 const midnight=Date.parse(day+"T00:00:00Z");
 return Number.isFinite(midnight)&&midnight-14*3600000>=now-7*86400000&&midnight+36*3600000<=now;
}
async function buildRelease(state:Replay,config:OperatorConfig,now:number){
 // Historical approvals remain auditable; only current, unexpired and
 // currently scoped approvals are included in the prepared release.
 const rows=[...state.active.values()].filter(r=>stamp(r.approval.expiresAt)>now&&r.approval.qualityPolicyVersion===config.qualityPolicyVersion&&config.allowedOrigins.includes(new URL(r.item.href).origin)&&freshPublicationDay(r.item.publicationDate,now)).sort((a,b)=>a.item.id.localeCompare(b.item.id));
 const items=rows.map(r=>r.item);
 const tombstones=[...state.withdrawals.values()].map(({id,revision,withdrawn})=>({id,revision,withdrawn})).sort((a,b)=>a.id.localeCompare(b.id));
 const contentHash=await websiteResearchHash({items,tombstones});
 const feed:ResearchFeed={schemaVersion:1,source:WEBSITE_RESEARCH_SOURCE,generatedAt:new Date(now).toISOString(),contentHash,items,tombstones};
 const trust:WebsiteResearchTrust={enabled:true,expectedContentHash:contentHash,qualityPolicyVersion:config.qualityPolicyVersion,allowedOrigins:[...config.allowedOrigins],approvals:rows.map(r=>r.approval),withdrawnIds:tombstones.map(t=>t.id),withdrawnUrls:[...state.withdrawals.values()].map(t=>t.href)};
 await verifyWebsiteResearchFeed(feed,trust,now);
 return {mode:"private-release-staging" as const,ledgerHead:state.head,feed,trust,publicationAllowed:false,automaticCollectionAuthorized:false};
}
async function applyOne(state:Replay,entry:SignedCommand,config:OperatorConfig,now:number){
 await authenticate(entry,config,state,now);
 const c=entry.command;
 const current=state.active.get(c.id);
 const prior=state.withdrawals.get(c.id);
 if(prior)throw Error("research_writer_withdrawn_identity");
 if(c.expectedRevision!==(current?.item.revision??0))throw Error("research_writer_revision_conflict");
 if(c.action==="withdraw"){
   if(!current||!hash(c.reasonHash))throw Error("research_writer_withdrawal");
   state.active.delete(c.id);state.withdrawals.set(c.id,{id:c.id,revision:c.expectedRevision+1,withdrawn:true,href:current.item.href});
 }else{
   const fields=exact(c.item,["href","label","publisher","publicationDate","track"]);
   const e=c.evidence;
   exact(e,["permissionEvidenceHash","qualityEvidenceHash","dedupEvidenceHash","sourceTitleHash","checkedAt","expiresAt","qualityPolicyVersion","importance","qualityScore","useScope","automaticCollectionAuthorized"]);
   if(![e.permissionEvidenceHash,e.qualityEvidenceHash,e.dedupEvidenceHash,e.sourceTitleHash].every(hash)||e.useScope!=="public-link-only"||e.automaticCollectionAuthorized!==false||!KEY.test(e.qualityPolicyVersion)||!validScore(e.importance)||!validScore(e.qualityScore)||stamp(e.checkedAt)>stamp(c.issuedAt)||stamp(e.expiresAt)<=stamp(c.issuedAt)||stamp(e.checkedAt)>=stamp(e.expiresAt))throw Error("research_writer_evidence");
   // Validate historic journal events independently of the current policy;
   // live changes also check current policy below in append().
   if(typeof fields.href!=="string"||await websiteResearchId(fields.href)!==c.id)throw Error("research_writer_identity");
   const item:ResearchItem={...c.item,id:c.id,revision:c.expectedRevision+1};
   const singleHash=await websiteResearchHash({items:[item],tombstones:[]});
   const temp:ResearchFeed={schemaVersion:1,source:WEBSITE_RESEARCH_SOURCE,generatedAt:c.issuedAt,contentHash:singleHash,items:[item],tombstones:[]};
   const approval:WebsiteResearchApproval={id:c.id,revision:item.revision,itemHash:await websiteResearchHash(item),decision:"approved-link-only",qualityDecision:"passed",qualityPolicyVersion:e.qualityPolicyVersion,sourceTitleHash:e.sourceTitleHash,checkedAt:e.checkedAt,expiresAt:e.expiresAt,importance:e.importance,qualityScore:e.qualityScore};
   await verifyWebsiteResearchFeed(temp,{enabled:true,expectedContentHash:singleHash,qualityPolicyVersion:e.qualityPolicyVersion,allowedOrigins:[],approvals:[],withdrawnIds:[],withdrawnUrls:[]},now);
   if(state.active.size>=96&&!current)throw Error("research_writer_capacity");
   state.active.set(c.id,{item,approval});
 }
 if(state.withdrawals.size>5000)throw Error("research_writer_capacity");
 state.journal.entries.push(structuredClone(entry));
 state.head=await websiteResearchHash(entry);state.lastIssuedAt=c.issuedAt;
}
async function replay(raw:unknown,config:OperatorConfig,now:number):Promise<Replay>{
 configGate(config);if(!Number.isFinite(now))throw Error("research_writer_time");
 const r=exact(raw,["schemaVersion","ledgerId","entries"]);
 if(r.schemaVersion!==1||r.ledgerId!==config.ledgerId||!Array.isArray(r.entries)||r.entries.length>MAX_COMMANDS)throw Error("research_writer_journal");
 const state:Replay={journal:emptyWebsiteResearchJournal(config),head:GENESIS,lastIssuedAt:"",active:new Map(),withdrawals:new Map()};
 for(const entry of r.entries)await applyOne(state,entry as SignedCommand,config,now);
 return state;
}
export async function appendWebsiteResearchCommand(raw:unknown,entry:SignedCommand,config:OperatorConfig,expectedHead:string,now:number){
 const state=await replay(raw,config,now);
 if(!hash(expectedHead)||state.head!==expectedHead)throw Error("research_writer_checkpoint");
 if(state.journal.entries.length>=MAX_COMMANDS)throw Error("research_writer_capacity");
 // Check signature and all immutable bindings first; no state escapes on error.
 await applyOne(state,entry,config,now);
 if(entry.command.action==="approve"){
   const {item,evidence}=entry.command;
   if(!config.allowedOrigins.includes(new URL(item.href).origin)||evidence.qualityPolicyVersion!==config.qualityPolicyVersion||stamp(evidence.expiresAt)<=now)throw Error("research_writer_current_policy");
   // Same conservative date rule as reader: day-only future/boundary is held.
   if(!freshPublicationDay(item.publicationDate,now))throw Error("research_writer_freshness");
 }
 const release=await buildRelease(state,config,now);
 return {journal:state.journal,head:state.head,release};
}
export async function stageWebsiteResearchRelease(raw:unknown,config:OperatorConfig,expectedHead:string,now:number){
 const state=await replay(raw,config,now);
 if(!hash(expectedHead)||state.head!==expectedHead)throw Error("research_writer_checkpoint");
 return buildRelease(state,config,now);
}
