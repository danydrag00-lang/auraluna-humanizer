/* Local compressed export from the already processed WAV. No network access. */
(()=>{'use strict';
const yieldUI=()=>new Promise(r=>setTimeout(r,0));
const ascii=s=>Uint8Array.from(s,c=>c.charCodeAt(0));
const zeros=n=>new Uint8Array(n);
const bytes=(...a)=>Uint8Array.from(a);
function u16(n){const a=zeros(2);new DataView(a.buffer).setUint16(0,n);return a;}
function u32(n){const a=zeros(4);new DataView(a.buffer).setUint32(0,n);return a;}
function join(...a){const n=a.reduce((s,x)=>s+x.length,0),r=zeros(n);let p=0;for(const x of a){r.set(x,p);p+=x.length;}return r;}
function box(t,...a){return join(u32(8+a.reduce((s,x)=>s+x.length,0)),ascii(t),...a);}
function full(t,flags,...a){return box(t,u32(flags),...a);}
function descriptor(tag,p){let n=p.length,b=[n&127];while((n>>=7)>0)b.unshift((n&127)|128);return join(bytes(tag,...b),p);}
const matrix=join(u32(65536),u32(0),u32(0),u32(0),u32(65536),u32(0),u32(0),u32(0),u32(0x40000000));
function makeM4a(parts,sizes,rate,ch,bitrate,asc,frames,firstTimestamp){
  const ftyp=box('ftyp',ascii('M4A '),u32(0),ascii('M4A isommp42'));
  const payload=sizes.reduce((a,b)=>a+b,0);
  if(payload+8>0xffffffff)throw Error('M4A exceeds 32-bit container size.');
  const total=sizes.length*1024,skip=Math.max(0,Math.round(-firstTimestamp*rate/1e6));
  if(Math.abs(total-skip-frames)>4096)throw Error('AAC encoded duration differs unexpectedly from source.');
  const duration=Math.min(frames,total-skip);
  if(duration<1)throw Error('Empty AAC track.');
  const mvhd=full('mvhd',0,zeros(8),u32(rate),u32(duration),u32(65536),u16(256),zeros(10),matrix,zeros(24),u32(2));
  const tkhd=full('tkhd',7,zeros(8),u32(1),u32(0),u32(duration),zeros(8),u16(0),u16(0),u16(256),u16(0),matrix,zeros(8));
  const edts=box('edts',full('elst',0,u32(1),u32(duration),u32(skip),u16(1),u16(0)));
  const mdhd=full('mdhd',0,zeros(8),u32(rate),u32(total),u16(0x55c4),u16(0));
  const hdlr=full('hdlr',0,u32(0),ascii('soun'),zeros(12),ascii('SoundHandler'),bytes(0));
  const smhd=full('smhd',0,zeros(4));
  const dinf=box('dinf',full('dref',0,u32(1),full('url ',1)));
  const dsi=descriptor(5,asc),dec=descriptor(4,join(bytes(0x40,0x15,0,0,0),u32(bitrate),u32(bitrate),dsi)),es=descriptor(3,join(u16(1),bytes(0),dec,descriptor(6,bytes(2))));
  const mp4a=box('mp4a',zeros(6),u16(1),zeros(8),u16(ch),u16(16),zeros(4),u32(rate*65536),full('esds',0,es));
  const stsd=full('stsd',0,u32(1),mp4a),stts=full('stts',0,u32(1),u32(sizes.length),u32(1024));
  // A single contiguous chunk containing all AAC access units.
  const stsc=full('stsc',0,u32(1),u32(1),u32(sizes.length),u32(1));
  const sizesArray=zeros(sizes.length*4),v=new DataView(sizesArray.buffer);for(let i=0;i<sizes.length;i++)v.setUint32(4*i,sizes[i]);
  const stsz=full('stsz',0,u32(0),u32(sizes.length),sizesArray);
  const stco=full('stco',0,u32(1),u32(ftyp.length+8));
  const moov=box('moov',mvhd,box('trak',tkhd,edts,box('mdia',mdhd,hdlr,box('minf',smhd,dinf,box('stbl',stsd,stts,stsc,stsz,stco)))));
  return new Blob([ftyp,u32(payload+8),ascii('mdat'),...parts,moov],{type:'audio/mp4'});
}
function collector(){let block=zeros(1024*1024),used=0,total=0,parts=[];return {append(data){let i=0;total+=data.length;while(i<data.length){const n=Math.min(data.length-i,block.length-used);block.set(data.subarray(i,i+n),used);used+=n;i+=n;if(used===block.length){parts.push(block);block=zeros(block.length);used=0;}}},finish(){if(used)parts.push(block.slice(0,used));return parts;},get total(){return total;}};}
function pcm16(a){const b=new Int16Array(a.length);for(let i=0;i<a.length;i++)b[i]=Math.max(-32768,Math.min(32767,Math.round(a[i]*32768*.891250938)));return b;}
function config(s,kbps){return {codec:'mp4a.40.2',sampleRate:s.rate,numberOfChannels:s.ch,bitrate:kbps*1000,aac:{format:'aac'}};}
async function supportsAAC(rate=48000,ch=2,kbps=256){try{return typeof AudioEncoder!=='undefined'&&(await AudioEncoder.isConfigSupported(config({rate,ch},kbps))).supported;}catch{return false;}}
async function mp3(s,kbps,progress,check){
  if(typeof lamejs==='undefined')throw Error('MP3 encoder failed to load. Refresh the website.');
  const encoder=new lamejs.Mp3Encoder(s.ch,s.rate,kbps),out=collector();
  for(let i=0;i<s.frames;i+=11520){check();const a=await s.get(i,Math.min(11520,s.frames-i));const l=pcm16(a[0]),r=s.ch===2?pcm16(a[1]):undefined;const b=s.ch===2?encoder.encodeBuffer(l,r):encoder.encodeBuffer(l);if(b.length)out.append(new Uint8Array(b.buffer,b.byteOffset,b.byteLength));if(i%115200===0){progress(99*i/s.frames,'Encoding MP3');await yieldUI();}}
  const b=encoder.flush();out.append(new Uint8Array(b.buffer,b.byteOffset,b.byteLength));check();
  // LAME CBR output: validate approximate size, allow frame padding and short-track headers.
  const expected=s.frames/s.rate*kbps*125;if(Math.abs(out.total-expected)>Math.max(4096,expected*.03))throw Error('MP3 size differs unexpectedly from requested bitrate.');
  return new Blob(out.finish(),{type:'audio/mpeg'});
}
async function aac(s,kbps,progress,check){
  const cfg=config(s,kbps);if(!await supportsAAC(s.rate,s.ch,kbps))throw Error('Native AAC/M4A encoding is unavailable in this browser. Choose MP3 instead.');
  let asc=null,failed=null,firstTimestamp=null;const sizes=[],out=collector();
  const encoder=new AudioEncoder({output(chunk,meta){try{if(meta?.decoderConfig?.description){const d=meta.decoderConfig.description;const b=d instanceof ArrayBuffer?new Uint8Array(d):new Uint8Array(d.buffer,d.byteOffset,d.byteLength);if(!asc)asc=b.slice();else if(asc.length!==b.length||asc.some((x,i)=>x!==b[i]))throw Error('AAC configuration changed during encoding.');}if(firstTimestamp===null)firstTimestamp=chunk.timestamp;const b=zeros(chunk.byteLength);chunk.copyTo(b);if(!b.length)throw Error('Empty AAC packet.');sizes.push(b.length);out.append(b);}catch(e){failed=e;}},error(e){failed=e;}});
  try{encoder.configure(cfg);for(let i=0;i<s.frames;i+=16384){check();if(failed)throw failed;const n=Math.min(16384,s.frames-i),a=await s.get(i,n),p=new Float32Array(n*s.ch);for(let k=0;k<s.ch;k++){for(let j=0;j<n;j++)p[k*n+j]=a[k][j]*.891250938;}const data=new AudioData({format:'f32-planar',sampleRate:s.rate,numberOfFrames:n,numberOfChannels:s.ch,timestamp:Math.round(i*1e6/s.rate),data:p});try{encoder.encode(data);}finally{data.close();}while(encoder.encodeQueueSize>8){check();if(failed)throw failed;await yieldUI();}if(i%163840===0){progress(99*i/s.frames,'Encoding AAC / M4A');await yieldUI();}}await encoder.flush();check();if(failed)throw failed;if(!asc||!sizes.length)throw Error('AAC encoder returned no usable decoder configuration.');return makeM4a(out.finish(),sizes,s.rate,s.ch,kbps*1000,asc,s.frames,firstTimestamp);}finally{if(encoder.state!=='closed')encoder.close();}
}
async function encodeSource(s,format,kbps,progress,check){if(!s||typeof s.get!=='function')throw Error('Verified PCM source required.');if(![32000,44100,48000].includes(s.rate))throw Error('Compressed export supports 32, 44.1 or 48 kHz masters. Use local FFmpeg for other sample rates.');if(![128,192,256,320].includes(kbps))throw Error('Invalid bitrate.');if(s.ch===1&&kbps===320&&format==='mp3')throw Error('For mono MP3, use 256 kbps or lower.');const result=format==='mp3'?await mp3(s,kbps,progress,check):format==='m4a'?await aac(s,kbps,progress,check):null;if(!result||!result.size)throw Error('No compressed file was produced.');return {file:result,duration:s.frames/s.rate,format,kbps};}
async function encode(file,format,kbps,progress,check){return encodeSource(await AuralunaLong.readWav(file),format,kbps,progress,check)}
window.AuralunaCompressed={encode,encodeSource,supportsAAC,makeM4a};
})();