'use strict';
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),cp=require('node:child_process'),assert=require('node:assert/strict');
const exec=(cmd,args)=>cp.execFileSync(cmd,args,{stdio:['ignore','pipe','pipe']});
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'auraluna-codecs-'));
async function main(){
 const w={},rate=48000,frames=144000,ch=2;
 const source={rate,frames,ch,async get(i,n){return Array.from({length:ch},(_,k)=>Float32Array.from({length:n},(_,j)=>.2*Math.sin(2*Math.PI*(220+k*220)*(i+j)/rate)))}};
 const js=fs.readFileSync('docs/vendor/lame.min.js','utf8')+'\n'+fs.readFileSync('docs/compressed.js','utf8');
 new Function('window','Blob','AuralunaLong',js)(w,Blob,{readWav:async()=>source});
 const inspect=(p,codec)=>{const data=JSON.parse(exec('ffprobe',['-v','error','-show_streams','-show_format','-of','json',p]));assert.equal(data.streams[0].codec_name,codec);assert.equal(Number(data.streams[0].sample_rate),rate);assert.equal(data.streams[0].channels,ch);assert(Math.abs(Number(data.format.duration)-frames/rate)<.15);exec('ffmpeg',['-v','error','-xerror','-i',p,'-f','null','-']);console.log(codec,data.format.duration,data.format.size);};
 for(const kbps of [128,192,256,320]){const r=await w.AuralunaCompressed.encode({},'mp3',kbps,()=>{},()=>{}),p=path.join(dir,kbps+'.mp3');fs.writeFileSync(p,Buffer.from(await r.file.arrayBuffer()));inspect(p,'mp3');}
 // Feed real AAC-LC access units to the exact browser muxer. This verifies the container, not browser-native encoding.
 const adts=path.join(dir,'source.aac');exec('ffmpeg',['-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=3','-ac','2','-c:a','aac','-b:a','256k','-f','adts',adts]);
 const data=fs.readFileSync(adts),parts=[],sizes=[];let p=0,asc;
 while(p+7<=data.length){assert.equal(data[p],255);assert.equal(data[p+1]&240,240);const profile=((data[p+2]>>6)&3)+1,index=(data[p+2]>>2)&15,channels=((data[p+2]&1)<<2)|(data[p+3]>>6);if(!asc)asc=Uint8Array.of((profile<<3)|(index>>1),((index&1)<<7)|(channels<<3));const len=((data[p+3]&3)<<11)|(data[p+4]<<3)|(data[p+5]>>5),head=(data[p+1]&1)?7:9;assert(len>head&&p+len<=data.length);const a=data.subarray(p+head,p+len);parts.push(a);sizes.push(a.length);p+=len;}
 assert.equal(p,data.length);
 const m=w.AuralunaCompressed.makeM4a(parts,sizes,rate,ch,256000,asc,frames,-1024*1e6/rate),file=path.join(dir,'result.m4a');fs.writeFileSync(file,Buffer.from(await m.arrayBuffer()));inspect(file,'aac');
 console.log('PASS: four MP3 bitrates and real-AAC M4A container decode.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(dir,{recursive:true,force:true}));
