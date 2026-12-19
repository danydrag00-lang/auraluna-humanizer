(()=>{'use strict';
function header(frames,rate,ch){const size=frames*ch*3;if(size+(size%2)>0xffffffff-36)throw Error("24-bit WAV exceeds RIFF size limit.");const a=new ArrayBuffer(44),v=new DataView(a),str=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i));};str(0,"RIFF");v.setUint32(4,36+size+(size%2),true);str(8,"WAVE");str(12,"fmt ");v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,ch,true);v.setUint32(24,rate,true);v.setUint32(28,rate*ch*3,true);v.setUint16(32,ch*3,true);v.setUint16(34,24,true);str(36,"data");v.setUint32(40,size,true);return a;}
function coefficients(type,rate,f,q,g=0){const w=2*Math.PI*Math.min(f,rate*.44)/rate,c=Math.cos(w),s=Math.sin(w),a=s/(2*q),A=10**(g/40);let b0,b1,b2,a0,a1,a2;if(type==="hp"){b0=(1+c)/2;b1=-(1+c);b2=b0;a0=1+a;a1=-2*c;a2=1-a;}else if(type==="peak"){b0=1+a*A;b1=-2*c;b2=1-a*A;a0=1+a/A;a1=-2*c;a2=1-a/A;}else{const t=Math.sqrt(2*A)*s;b0=A*((A+1)+(A-1)*c+t);b1=-2*A*((A-1)+(A+1)*c);b2=A*((A+1)+(A-1)*c-t);a0=(A+1)-(A-1)*c+t;a1=2*((A-1)-(A+1)*c);a2=(A+1)-(A-1)*c-t;}return [b0/a0,b1/a0,b2/a0,a1/a0,a2/a0];}
// Linked dynamic presence control. Subtract the bandpass only during
// prominent upper-mid energy. Keep histories across streaming blocks.
function softPresence(rate,strength){
 const w=2*Math.PI*Math.min(3300,rate*.35)/rate,a=Math.sin(w)/(2*1.05);
 const b=a/(1+a),c=2*Math.cos(w)/(1+a),d=(1-a)/(1+a);
 const attack=1-Math.exp(-1/(rate*.003)),release=1-Math.exp(-1/(rate*.14));
 const pair=[0,0];let l1=0,l2=0,r1=0,r2=0,env=0,cut=0;
 return (l,r)=>{
  const u=b*l+l1,v=b*r+r1;
  l1=c*u+l2;r1=c*v+r2;l2=-b*l-d*u;r2=-b*r-d*v;
  const energy=Math.max(u*u,v*v);
  env+=(energy-env)*(energy>env?attack:release);
  const target=.30*strength*Math.max(0,(env-.0004)/(env+.0025));
  cut+=(target-cut)*(target>cut?attack:release);
  pair[0]=l-cut*u;pair[1]=r-cut*v;
  return pair;
 };
}
function processor(s,rate,ch){
 const presence=s.softPresence?softPresence(rate,Math.min(1,s.softPresence)):null;
const co=[];if(s.rumble)co.push(coefficients("hp",rate,Number(s.rumbleHz)||25,.707));if(s.harsh){co.push(coefficients("peak",rate,3100,.9,-3.5*s.harsh/100));co.push(coefficients("shelf",rate,6500,.707,-4*s.harsh/100));}if(s.warmth)co.push(coefficients("peak",rate,240,.8,2.5*s.warmth/100));if(s.bass)co.push(coefficients("peak",rate,Number(s.bassHz)||100,.65,s.bass));if(s.mid)co.push(coefficients("peak",rate,Number(s.midHz)||1000,Number(s.midQ)||.7,s.mid));if(s.treble)co.push(coefficients("shelf",rate,Number(s.trebleHz)||6500,.707,s.treble));const ranges=[[20,60],[60,250],[250,500],[500,2000],[2000,4000],[4000,6000],[6000,20000]];ranges.forEach(([a,b],i)=>{const g=Math.max(-6,Math.min(3,Number(s['band'+i])||0)),f=Math.sqrt(a*b);if(g&&f<rate*.44)co.push(coefficients('peak',rate,f,Math.max(.3,f/(b-a)),g));});const root=Number(s.humRoot),depth=Math.max(0,Math.min(6,Number(s.humDepth)||0));if([50,60].includes(root)&&depth>0){for(let n=1;n<=3;n++){const f=root*n;if(f<rate*.44)co.push(coefficients('peak',rate,f,f/3,-depth));}}const states=Array.from({length:ch},()=>co.map(()=>[0,0]));const ap=s.adaptivePlan||{},af=ap.filters||[],az=Array.from({length:ch},()=>af.map(()=>[0,0])),ag=af.map(()=>0),ac=af.map(f=>coefficients('peak',rate,f.f,f.q,0));let cursor=0,level=0,levelGain=1,transientEnv=0,transientGain=1;const tm=s.relax ? .68:Math.max(0,Math.min(.3,(ap.transient||0)*.3)),ta=Math.exp(-1/(rate*(s.relax ? .004:.012))),tr=Math.exp(-1/(rate*.35));const interval=Math.max(1,Math.round(rate*.02)),step=.20*(1-.7*(ap.transition||0));function at(v,t){if(!v||!v.length)return 0;const j=Math.min(v.length-1,Math.floor(t)),k=Math.min(v.length-1,j+1);return v[j]+(v[k]-v[j])*(t-j)}function adapt(){const t=cursor/rate;for(let j=0;j<af.length;j++){const goal=at(af[j].values,t);ag[j]+=Math.max(-step,Math.min(step,goal-ag[j]));ac[j]=coefficients('peak',rate,af[j].f,af[j].q,ag[j])}const goal=at(ap.level,t);level+=Math.max(-step,Math.min(step,goal-level));levelGain=10**(level/20)}function dynamicFilter(x,k){for(let j=0;j<ac.length;j++){const a=ac[j],z=az[k][j],y=a[0]*x+z[0];z[0]=a[1]*x-a[3]*y+z[1];z[1]=a[2]*x-a[4]*y;x=y}return x*levelGain}let env=0,gate=1,comp=1,sleepPower=0,sleepGain=1;
const average=1-Math.exp(-1/(rate*.045)),ease=1-Math.exp(-1/(rate*.65));const attack=Math.exp(-1/(rate*.006)),release=Math.exp(-1/(rate*.2)),smooth=Math.exp(-1/(rate*.06)),ca=Math.exp(-1/(rate*.03)),cr=Math.exp(-1/(rate*.35)),floor=1-.8*s.noise/100,exponent=1/(1+1.5*s.dynamics/100)-1,width=s.stereo/100;function filter(x,k){for(let j=0;j<co.length;j++){const a=co[j],z=states[k][j],y=a[0]*x+z[0];z[0]=a[1]*x-a[3]*y+z[1];z[1]=a[2]*x-a[4]*y;x=y;}return x;}return function(data){const l=data[0],r=ch===2?data[1]:null;for(let i=0;i<l.length;i++){if(cursor%interval===0)adapt();let x=dynamicFilter(filter(l[i],0),0),y=r?dynamicFilter(filter(r[i],1),1):x;cursor++;if(presence){const pair=presence(x,y);x=pair[0];y=pair[1]}if(r){const m=(x+y)*.5,d=(x-y)*.5*width;x=m+d;y=m-d;}if(s.noise||s.dynamics){const p=Math.max(Math.abs(x),Math.abs(y)),k=p>env?attack:release;env=k*env+(1-k)*p;if(s.noise){const target=floor+(1-floor)*Math.min(1,env/.005);gate=smooth*gate+(1-smooth)*target;}if(s.dynamics){const target=env>.1?(env/.1)**exponent:1,k2=target<comp?ca:cr;comp=k2*comp+(1-k2)*target;}}if(tm){const p=Math.max(Math.abs(x),Math.abs(y)),k=p>transientEnv?ta:tr;transientEnv=k*transientEnv+(1-k)*p;const knee=s.relax ? .14 : .25;
const target=transientEnv>knee?Math.max(s.relax ? .73 : 0,Math.pow(transientEnv/knee,1/1.35-1)):1;const tc=target<transientGain?ta:tr;transientGain=tc*transientGain+(1-tc)*target;const g=1-tm*(1-transientGain);x*=g;y*=g}if(s.deepSleep){
 // Gently narrow loud/soft contrast before measuring the final trim.
 sleepPower+=average*(Math.max(x*x,y*y)-sleepPower);
 const over=Math.max(0,sleepPower-.0016);
 const goal=1-.22*over/(over+.004);
 sleepGain+=(goal<sleepGain?average:ease)*(goal-sleepGain);
 x*=sleepGain;y*=sleepGain;
}
l[i]=x*gate*comp;if(r)r[i]=y*gate*comp;}return data;};}
function decode(buffer,n,ch,bits,format){const v=new DataView(buffer),a=Array.from({length:ch},()=>new Float32Array(n)),bytes=bits/8;for(let i=0;i<n;i++)for(let k=0;k<ch;k++){const p=(i*ch+k)*bytes;let x;if(format===3)x=v.getFloat32(p,true);else if(bits===16)x=v.getInt16(p,true)/32768;else if(bits===24){const z=v.getUint8(p)|(v.getUint8(p+1)<<8)|(v.getUint8(p+2)<<16);x=(z<<8>>8)/8388608;}else if(bits===32)x=v.getInt32(p,true)/2147483648;else x=(v.getUint8(p)-128)/128;a[k][i]=Number.isFinite(x)?x:0;}return a;}
function encoder(){let seed=41853;function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;}return function(a,g){const ch=a.length,n=a[0].length,b=new Uint8Array(n*ch*3);let sum=0,peak=0;for(let i=0;i<n;i++)for(let k=0;k<ch;k++){const x=a[k][i]*g;const q=Math.max(-8388608,Math.min(8388607,Math.round(x*8388608+rand()-rand()))),p=(i*ch+k)*3;b[p]=q;b[p+1]=q>>8;b[p+2]=q>>16;const z=q/8388608;sum+=z*z;peak=Math.max(peak,Math.abs(z));}return {buffer:b,sum,peak,n:n*ch};};}
function measure(data){let sum=0,peak=0,n=0;for(const a of data){n+=a.length;for(let i=0;i<a.length;i++){const x=a[i];sum+=x*x;peak=Math.max(peak,Math.abs(x));}}return {sum,peak,n};}

function stats(ch){return {sum:0,peak:0,n:0,channelSum:Array(ch).fill(0),channelPeak:Array(ch).fill(0)};}
function accumulate(a,data){for(let k=0;k<data.length;k++){const x=data[k];let sum=0,peak=0;for(let i=0;i<x.length;i++){const v=x[i];sum+=v*v;peak=Math.max(peak,Math.abs(v));}a.channelSum[k]+=sum;a.channelPeak[k]=Math.max(a.channelPeak[k],peak);a.sum+=sum;a.peak=Math.max(a.peak,peak);a.n+=x.length;}}
function balanceGains(a,s){const g=a.channelSum.map(()=>1);if(g.length!==2)return g;const [l,r]=a.channelSum;if(s.autoBalance&&Math.min(l,r)>0&&Math.min(l,r)/Math.max(l,r)>.0001){const diff=10*Math.log10(l/r);if(Math.abs(diff)>.2)g[diff>0?0:1]*=10**(-Math.min(6,Math.abs(diff))/20);}const b=Math.max(-100,Math.min(100,Number(s.balance)||0))/100;if(b>0)g[0]*=1-b;else if(b<0)g[1]*=1+b;return g;}
// Sliding per-channel power, carried across block boundaries.
function sleepMeter(rate,ch,frames){
 const size=Math.min(frames,Math.round(rate*.4));
 const buffers=Array.from({length:ch},()=>new Float64Array(size));
 const sums=new Float64Array(ch), maxima=new Float64Array(ch);
 let offset=0;
 return {maxima,read(data){
  for(let k=0;k<ch;k++){
   const x=data[k],ring=buffers[k];let pos=offset,sum=sums[k],max=maxima[k]*size;
   for(let i=0;i<x.length;i++){
    const power=x[i]*x[i];sum+=power-ring[pos];ring[pos]=power;
    if(++pos===size)pos=0;
    if(sum>max)max=sum;
   }
   sums[k]=sum;maxima[k]=max/size;
  }
  offset=(offset+data[0].length)%size;
 }};
}
function masterGain(a,g,s){let sum=0,peak=0;for(let k=0;k<g.length;k++){sum+=a.channelSum[k]*g[k]**2;peak=Math.max(peak,a.channelPeak[k]*g[k]);}const rms=sum>0?10*Math.log10(sum/a.n):-Infinity,p=peak>0?20*Math.log10(peak):-Infinity;// Relax applies one measured trim across both channels, without lifting quiet tails.
const norm=s.relax ? Math.min(0,-26-rms) :
 s.normalize&&Number.isFinite(rms)?Math.min(12,s.level-rms):0;let desired=norm+(Number(s.volumeDb)||0);
if(s.deepSleep){
 const power=Math.max(...g.map((gain,k)=>gain*gain*a.meter.maxima[k]));
 const trim=Math.min(0,-32-rms,-26-10*Math.log10(power));
 desired=trim+Math.min(0,Number(s.volumeDb)||0);
}return {gain:10**(Math.min(desired,s.peak-p-.1)/20),desiredDb:desired};}
function applyFades(data,offset,frames,rate,s){const a=Math.min(Math.floor(frames/2),Math.round(Math.max(0,s.fadeIn||0)*rate)),b=Math.min(Math.floor(frames/2),Math.round(Math.max(0,s.fadeOut||0)*rate));if(!a&&!b)return data;for(let i=0;i<data[0].length;i++){const t=offset+i;let g=1;if(a&&t<a)g*=.5-.5*Math.cos(Math.PI*t/a);if(b&&frames-1-t<b)g*=.5-.5*Math.cos(Math.PI*(frames-1-t)/b);if(g!==1)for(const x of data)x[i]*=g;}return data;}
function mixChannels(data,g){for(let k=0;k<data.length;k++)if(g[k]!==1)for(let i=0;i<data[k].length;i++)data[k][i]*=g[k];return data;}
function imbalance(a){return a.channelSum?.length===2&&Math.min(...a.channelSum)>0?10*Math.log10(a.channelSum[0]/a.channelSum[1]):null;}
const ascii=(v,o,n)=>String.fromCharCode(...new Uint8Array(v.buffer,v.byteOffset+o,n));
const db=x=>x>0?20*Math.log10(x):-Infinity;
async function readWav(file){const v=new DataView(await file.slice(0,12).arrayBuffer());if(v.byteLength<12||ascii(v,0,4)!=="RIFF"||ascii(v,8,4)!=="WAVE")return null;let off=12,fmt=null,start=0,size=0;while(off+8<=file.size){const h=new DataView(await file.slice(off,off+8).arrayBuffer()),id=ascii(h,0,4),len=h.getUint32(4,true);if(off+8+len>file.size)throw Error("Truncated WAV file.");if(id==="fmt "){const f=new DataView(await file.slice(off+8,off+8+Math.min(len,40)).arrayBuffer());if(f.byteLength<16)throw Error("Invalid WAV format.");let format=f.getUint16(0,true),ch=f.getUint16(2,true),rate=f.getUint32(4,true),align=f.getUint16(12,true),bits=f.getUint16(14,true);if(format===65534&&f.byteLength>=40)format=f.getUint16(24,true);if(!((format===1&&[8,16,24,32].includes(bits))||(format===3&&bits===32))||![1,2].includes(ch)||align!==ch*bits/8||rate<8000||rate>192000)throw Error("Use mono/stereo PCM WAV (8–32-bit integer or 32-bit float).");fmt={format,ch,rate,bits,align};}if(id==="data"){start=off+8;size=len;}if(fmt&&start)break;off+=8+len+(len%2);}if(!fmt||!start||size%fmt.align||size===0)throw Error("Invalid WAV data.");const frames=size/fmt.align;return {...fmt,frames,duration:frames/fmt.rate,async get(i,n){return decode(await file.slice(start+i*fmt.align,start+(i+n)*fmt.align).arrayBuffer(),n,fmt.ch,fmt.bits,fmt.format);}};}
function fromBuffer(b){return {ch:b.numberOfChannels,rate:b.sampleRate,frames:b.length,duration:b.duration,async get(i,n){return Array.from({length:b.numberOfChannels},(_,k)=>b.getChannelData(k).slice(i,i+n));}};}
function tuneSource(source,from,to){
  if(!Number.isFinite(from)||!Number.isFinite(to)||from<400||from>550||to<400||to>550)throw Error("Tuning reference must be 400–550 Hz.");
  const ratio=to/from;
  if(Math.abs(ratio-1)<1e-12)return source;
  const frames=Math.round(source.frames/ratio),rate=source.rate,ch=source.ch;
  if(frames<1||frames/rate>14400||frames*ch*3>0xffffffff-37)throw Error("Tuning would exceed the four-hour or WAV size limit.");
  // Polyphase windowed-sinc resampler: global sample coordinates avoid chunk seams.
  const half=24,phases=1024,taps=half*2,cutoff=.96*Math.min(1,1/ratio),table=new Float64Array((phases+1)*taps);
  for(let p=0;p<=phases;p++){let sum=0;for(let j=0;j<taps;j++){const x=j-half+1-p/phases,v=Math.abs(x)<1e-12?cutoff:Math.sin(Math.PI*cutoff*x)/(Math.PI*x),w=Math.abs(x)<half?.5+.5*Math.cos(Math.PI*x/half):0;table[p*taps+j]=v*w;sum+=v*w;}for(let j=0;j<taps;j++)table[p*taps+j]/=sum;}
  return {frames,rate,ch,duration:frames/rate,ratio,async get(i,n){const lo=Math.max(0,Math.floor(i*ratio)-half+1),hi=Math.min(source.frames,Math.floor((i+n-1)*ratio)+half+1),a=await source.get(lo,hi-lo),out=Array.from({length:ch},()=>new Float32Array(n));
    for(let k=0;k<n;k++){const pos=(i+k)*ratio,base=Math.floor(pos),phase=Math.round((pos-base)*phases)*taps;
      for(let c=0;c<ch;c++){let v=0;for(let j=0;j<taps;j++){const ix=Math.max(0,Math.min(source.frames-1,base+j-half+1))-lo;v+=a[c][ix]*table[phase+j];}out[c][k]=v;}}
    return out;
  }};
}
async function process(input,s,progress,check){const source=s.retune?tuneSource(input,Number(s.sourceHz),Number(s.targetHz)):input;const tuned=source!==input;const {frames,rate,ch}=source;const bytes=frames*ch*3;const hdr=s.compactOnly?null:header(frames,rate,ch),block=65536,original=stats(ch),clean=stats(ch),out=stats(ch);if(s.deepSleep)clean.meter=sleepMeter(rate,ch,frames);const merge=(a,b)=>{a.sum+=b.sum;a.peak=Math.max(a.peak,b.peak);a.n+=b.n;};const toMetrics=a=>({rms:db(Math.sqrt(a.sum/a.n)),peak:db(a.peak),imbalance:imbalance(a)});const tick=()=>new Promise(r=>setTimeout(r,0));let p=processor(s,rate,ch);if(tuned){for(let i=0;i<input.frames;i+=block){check();accumulate(original,await input.get(i,Math.min(block,input.frames-i)));if(i%(block*8)===0){progress(15*i/input.frames,"Measuring original recording");await tick();}}}for(let i=0;i<frames;i+=block){check();const a=await source.get(i,Math.min(block,frames-i));if(!tuned)accumulate(original,a);const processed=applyFades(p(a),i,frames,rate,s);clean.meter?.read(processed);accumulate(clean,processed);if(i%(block*8)===0){progress((tuned?15:0)+(tuned?35:50)*i/frames,"Pass 1/2 · analysing complete track");await tick();}}const gains=balanceGains(clean,s),master=masterGain(clean,gains,s),g=master.gain;if(s.compactOnly){
 // Repeatable sequential PCM renderer. Each pass starts at frame zero with fresh filter state.
 // No WAV, OPFS, full-length PCM buffer or browser storage quota needed.
 let cursor=0,render=processor(s,rate,ch);const pcmSource={frames,rate,ch,duration:frames/rate,async get(i,n){
  if(i===0){cursor=0;render=processor(s,rate,ch)}
  if(i!==cursor||n<1||i+n>frames)throw Error('Compact master requires sequential reads from frame zero.');
  check();const data=mixChannels(applyFades(render(await source.get(i,n)),i,frames,rate,s),gains);
  for(const channel of data)for(let k=0;k<channel.length;k++)channel[k]*=g;
  cursor+=n;return data;
 }};
 for(let i=0;i<frames;i+=block){check();accumulate(out,await pcmSource.get(i,Math.min(block,frames-i)));if(i%(block*8)===0){progress(50+49*i/frames,'Verifying streamed PCM');await tick()}}
 const exported=toMetrics(out);if(exported.peak>s.peak+.01)throw Error('Streamed PCM exceeded selected sample peak ceiling.');
 return {file:null,pcmSource,original:toMetrics(original),exported,frames,rate,ch,gainDb:db(g),balanceDb:gains.map(db),desiredDb:master.desiredDb,tuningRatio:source.ratio||1,sourceDuration:input.frames/input.rate,async remove(){}};
 }let root=null,name=null,handle=null,writer=null,parts=null;try{if(bytes>128*1024*1024){if(!navigator.storage?.getDirectory)throw Error("Large exports need browser disk storage. Use current Chrome or Edge.");root=await navigator.storage.getDirectory();name="auraluna-"+crypto.randomUUID()+".wav";const estimate=await navigator.storage.estimate();if(Number.isFinite(estimate.quota)&&Number.isFinite(estimate.usage)&&estimate.quota-estimate.usage<bytes+10485760)throw Error('WAV needs '+Math.ceil((bytes+10485760)/1e6)+' MB browser storage; only '+Math.max(0,Math.floor((estimate.quota-estimate.usage)/1e6))+' MB available. Select Direct M4A / MP3 and restore again.');handle=await root.getFileHandle(name,{create:true});writer=await handle.createWritable();await writer.write(hdr);}else parts=[hdr];p=processor(s,rate,ch);const encode=encoder();for(let i=0;i<frames;i+=block){check();const a=await source.get(i,Math.min(block,frames-i)),mixed=mixChannels(applyFades(p(a),i,frames,rate,s),gains),result=encode(mixed,g);accumulate(out,decode(result.buffer.buffer,mixed[0].length,ch,24,1));if(writer)await writer.write(result.buffer);else parts.push(result.buffer);if(i%(block*8)===0){progress(50+49*i/frames,"Pass 2/2 · restoring and writing 24-bit WAV");await tick();}}check();if(bytes%2){if(writer)await writer.write(new Uint8Array(1));else parts.push(new Uint8Array(1));}if(writer){await writer.close();writer=null;}const file=handle?await handle.getFile():new Blob(parts,{type:"audio/wav"});if(file.size!==bytes+44+(bytes%2))throw Error("Export length verification failed.");const exported=toMetrics(out);if(exported.peak>s.peak+.01)throw Error("Export exceeded selected sample peak ceiling.");return {file,original:toMetrics(original),exported,frames,rate,ch,gainDb:db(g),balanceDb:gains.map(db),desiredDb:master.desiredDb,tuningRatio:source.ratio||1,sourceDuration:input.frames/input.rate,async remove(){if(root&&name)await root.removeEntry(name).catch(()=>{});}};}catch(e){if(writer)await writer.abort().catch(()=>{});if(root&&name)await root.removeEntry(name).catch(()=>{});throw e;}}
window.AuralunaLong={readWav,fromBuffer,process,tuneSource};
})();
