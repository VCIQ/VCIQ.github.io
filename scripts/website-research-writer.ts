/** Operator-only local CLI. It intentionally has no network or production writer. */
import {openSync,closeSync,readFileSync,writeFileSync,fsyncSync,renameSync,unlinkSync,lstatSync,existsSync} from "node:fs";
import {dirname,resolve} from "node:path";
import {randomBytes} from "node:crypto";
import {appendWebsiteResearchCommand,emptyWebsiteResearchJournal,stageWebsiteResearchRelease,type OperatorConfig,type SignedCommand} from "../lib/website-research-writer";

const LIMIT=4*1024*1024;
function load(path:string){
 const s=lstatSync(path);if(!s.isFile()||s.isSymbolicLink()||s.size>LIMIT)throw Error("research_writer_input_file");
 return JSON.parse(readFileSync(path,"utf8")) as unknown;
}
function atomicWrite(path:string,value:unknown){
 const tmp=path+".tmp-"+randomBytes(8).toString("hex"),data=JSON.stringify(value,null,2)+"\n";
 if(Buffer.byteLength(data)>LIMIT)throw Error("research_writer_output_limit");
 let fd:number|undefined;
 try{fd=openSync(tmp,"wx",0o600);writeFileSync(fd,data,"utf8");fsyncSync(fd);closeSync(fd);fd=undefined;renameSync(tmp,path);const dir=openSync(dirname(path),"r");try{fsyncSync(dir);}finally{closeSync(dir);}}
 finally{if(fd!==undefined)closeSync(fd);if(existsSync(tmp))unlinkSync(tmp);}
}
async function main(){
 const [action,configArg,journalArg,checkpoint,extra]=process.argv.slice(2);
 if(!["apply","stage"].includes(action)||!configArg||!journalArg||!checkpoint||!extra||process.argv.length!==7)throw Error("Usage: apply|stage CONFIG JOURNAL EXPECTED_HEAD COMMAND_OR_NEW_STAGE_FILE");
 const configPath=resolve(configArg),journal=resolve(journalArg),other=resolve(extra);
 if(new Set([configPath,journal,other]).size!==3)throw Error("research_writer_distinct_paths");
 const config=load(configPath) as OperatorConfig;
 // Never use caller-specified now for live CLI.
 const now=Date.now(),lock=journal+".lock";
 const fd=openSync(lock,"wx",0o600);
 try{
   const raw=existsSync(journal)?load(journal):emptyWebsiteResearchJournal(config);
   if(action==="apply"){
     const result=await appendWebsiteResearchCommand(raw,load(other) as SignedCommand,config,checkpoint,now);
     atomicWrite(journal,result.journal);
     console.log(JSON.stringify({mode:"private_journal_applied",head:result.head,items:result.release.feed.items.length,tombstones:result.release.feed.tombstones.length,publicationAllowed:false}));
   }else{
     if(existsSync(other))throw Error("research_writer_stage_exists");
     const release=await stageWebsiteResearchRelease(raw,config,checkpoint,now);
     // Stage and journal contain trusted/private material; neither is a public feed.
     const out=openSync(other,"wx",0o600);
     try{const data=JSON.stringify(release,null,2)+"\n";if(Buffer.byteLength(data)>LIMIT)throw Error("research_writer_output_limit");writeFileSync(out,data,"utf8");fsyncSync(out);}finally{closeSync(out);}
     console.log(JSON.stringify({mode:"private_release_staged",head:release.ledgerHead,items:release.feed.items.length,tombstones:release.feed.tombstones.length,publicationAllowed:false}));
   }
 }finally{closeSync(fd);unlinkSync(lock);}
}
main().catch(e=>{console.error(e instanceof Error?e.message:"research_writer_failed");process.exitCode=1;});
