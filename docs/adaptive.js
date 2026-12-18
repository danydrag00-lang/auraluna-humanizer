(()=>{'use strict';
const BANDS=[[20,60],[60,250],[250,500],[500,2000],[2000,4000],[4000,6000],[6000,20000]];
const MAINS=[...new Set([50,60].flatMap(f=>Array.from({length:6},(_,i)=>f*(i+1))))].sort((a,b)=>a-b);
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),db=x=>10*Math.log10(Math.max(1e-20,x));
const quant=(a,q)=>{if(!a.length)return -120;const s=[...a].sort((x,y)=>x-y);return s[Math.floor((s.length-1)*q)]};
const tick=()=>new Promise(r=>setTimeout(r,0));
const cache=new Map();
function fft(x){
 const n=x.length;let c=cache.get(n);
 if(!c){const rev=new Uint32Array(n),cos=new Float64Array(n/2),sin=new Float64Array(n/2);for(let i=1;i<n;i++)rev[i]=(rev[i>>1]>>1)|((i&1)*(n>>1));for(let i=0;i<n/2;i++){cos[i]=Math.cos(2*Math.PI*i/n);sin[i]=-Math.sin(2*Math.PI*i/n)}c={rev,cos,sin};cache.set(n,c)}
 const re=new Float64Array(n),im=new Float64Array(n);for(let i=0;i<n;i++)re[c.rev[i]]=x[i]*(.5-.5*Math.cos(2*Math.PI*i/n));
 for(let m=2;m<=n;m*=2){const h=m/2,step=n/m;for(let i=0;i<n;i+=m)for(let j=0;j<h;j++){const a=i+j,b=a+h,k=j*step,tr=re[b]*c.cos[k]-im[b]*c.sin[k],ti=re[b]*c.sin[k]+im[b]*c.cos[k];re[b]=re[a]-tr;im[b]=im[a]-ti;re[a]+=tr;im[a]+=ti}}
 return Float64Array.from({length:n/2+1},(_,i)=>re[i]**2+im[i]**2);
}
function bandEnergy(p,rate,n){const out=Array(7).fill(0);let total=0;for(let i=1;i<p.length;i++){const f=i*rate/n;total+=p[i];for(let b=0;b<7;b++)if(f>=BANDS[b][0]&&f<BANDS[b][1]){out[b]+=p[i];break}}return out.map(v=>db(v/Math.max(total,1e-20)))}
function lowLine(p,k){const center=p[k-1]+p[k]+p[k+1],neighbor=[];for(let j=k-12;j<=k+12;j++)if(Math.abs(j-k)>=4)neighbor.push(p[j]);return {center,prom:db(center/(3*Math.max(1e-20,quant(neighbor,.5))))}}
function spans(ids){const out=[];for(const i of ids){if(out.length&&out[out.length-1][1]===i)out[out.length-1][1]=i+1;else out.push([i,i+1])}return out}
async function analyse(source,progress=()=>{},check=()=>{}){
 const {rate,frames,ch}=source,rows=[],lineHits=new Map(MAINS.map(f=>[f,[]])),lineEnergy=new Map(MAINS.map(f=>[f,0])),meanLow=new Float64Array(1025),mod=[],stereo=[];let count=0,sub=0,all=0,peak=0,sq=0,nAll=0,quiet=0,lr=0,ll=0,rr=0;
 for(let start=0;start<frames;start+=rate){
  check();const n=Math.min(rate,frames-start),a=await source.get(start,n),index=Math.floor(start/rate);let energy=0;
  for(let i=0;i<n;i++){for(let c=0;c<ch;c++){const x=a[c][i];if(!Number.isFinite(x))throw Error('Non-finite audio sample');energy+=x*x;peak=Math.max(peak,Math.abs(x))}if(ch===2){ll+=a[0][i]**2;rr+=a[1][i]**2;lr+=a[0][i]*a[1][i]}}
  sq+=energy;nAll+=n*ch;const rms=db(energy/(n*ch));if(rms<-65||n<rate*.75){quiet++;rows.push({rms,bands:null});if(index%4===0){progress(start/frames);await tick()}continue}
  // Short broadband FFT per channel; low-frequency FFT spans the whole second.
  const N=8192,lowN=2048,wide=new Float64Array(N/2+1),low=new Float64Array(lowN/2+1);
  for(let c=0;c<ch;c++){
   const x=a[c],b=new Float64Array(N),lo=new Float64Array(lowN);let off=Math.max(0,Math.floor((n-N)/2));b.set(x.subarray(off,Math.min(n,off+N)));
   for(let j=0;j<lowN;j++){const from=Math.floor(j*rate/lowN),to=Math.min(n,Math.floor((j+1)*rate/lowN));let sum=0;for(let k=from;k<to;k++)sum+=x[k];lo[j]=to>from?sum/(to-from):0}
   const wp=fft(b),lp=fft(lo);for(let j=0;j<wide.length;j++)wide[j]+=wp[j];for(let j=0;j<low.length;j++)low[j]+=lp[j];
  }
  const lt=low.reduce((x,y)=>x+y,0);const bands=bandEnergy(wide,rate,N);let below=0;for(let j=1;j<20;j++)below+=low[j];sub+=below;all+=lt;
  const lowBands=BANDS.slice(0,3).map(([lo,hi])=>{let e=0;for(let f=lo;f<hi;f++)e+=low[f];return e/Math.max(lt,1e-20)}),lineParts={};for(const f of MAINS){lineParts[f]=BANDS.slice(0,3).map(([lo,hi])=>{let e=0;for(let j=Math.max(lo,f-4);j<Math.min(hi,f+5);j++)e+=low[j];return e/Math.max(lt,1e-20)})}rows.push({rms,bands,lowBands,lineParts});count++;
  for(let j=0;j<low.length;j++)meanLow[j]+=low[j]/Math.max(lt,1e-20);
  for(const f of MAINS){const q=lowLine(low,f),fraction=q.center/Math.max(lt,1e-20);lineEnergy.set(f,lineEnergy.get(f)+fraction);if(q.prom>=18&&fraction>=.00015&&fraction<=.10&&q.center>=.8*low.slice(f-4,f+5).reduce((x,y)=>x+y,0))lineHits.get(f).push({index,fraction,prom:q.prom})}
  // 10 ms linked and stereo-difference envelope modulation, heuristic only.
  const env=[],bal=[];for(let j=0;j<100;j++){const from=Math.floor(j*rate/100),to=Math.min(n,Math.floor((j+1)*rate/100));if(to<=from)break;let e0=0,e1=0;for(let k=from;k<to;k++){e0+=a[0][k]**2;if(ch===2)e1+=a[1][k]**2}const x=Math.sqrt(e0/(to-from)),y=ch===2?Math.sqrt(e1/(to-from)):x;env.push((x+y)/2);bal.push((x-y)/(x+y+1e-9))}
  function periodic(v){if(v.length<75)return null;const m=v.reduce((a,b)=>a+b,0)/v.length,energy=v.reduce((a,b)=>a+(b-m)**2,0);if(energy<1e-10)return null;let best=0,hz=0;for(let f=2;f<=18;f++){let re=0,im=0;for(let k=0;k<v.length;k++){const x=v[k]-m,t=2*Math.PI*f*k/100;re+=x*Math.cos(t);im+=x*Math.sin(t)}let p=2*(re*re+im*im)/(v.length*energy);if(p>best){best=p;hz=f}}return best>.65?{second:index,rateHz:hz,periodicity:+best.toFixed(3)}:null}
  const e=periodic(env),st=ch===2?periodic(bal):null;if(e&&mod.length<300)mod.push(e);if(st&&stereo.length<300)stereo.push(st);
  if(index%4===0){progress(start/frames);await tick()}
 }
 const active=rows.filter(x=>x.bands),levels=active.map(x=>x.rms),median=BANDS.map((_,k)=>quant(active.map(x=>x.bands[k]),.5)),quietLimit=quant(levels,.35),quietCount=rows.filter(x=>x.bands&&x.rms<=quietLimit).length,variation=quant(levels,.85)-quant(levels,.15);
 const candidates=MAINS.map(f=>{const hits=lineHits.get(f),coverage=hits.length/Math.max(1,count),quietCoverage=hits.filter(x=>rows[x.index].rms<=quietLimit).length/Math.max(1,quietCount);return {hz:f,coverage,quietCoverage,medianFraction:quant(hits.map(x=>x.fraction),.5),prominenceDb:quant(hits.map(x=>x.prom),.5),intervals:spans(hits.map(x=>x.index)),hits:hits.length}}).filter(x=>x.hits>=8&&x.coverage>=.35);
 const confirmed=new Set();for(const f of [50,60]){const group=candidates.filter(x=>x.hz%f===0&&x.hz<=6*f&&x.coverage>=.65&&x.quietCoverage>=.6&&x.medianFraction<.08);if(group.length>=2&&group.some(x=>x.hz===f)&&variation>=2.5)group.forEach(x=>confirmed.add(x.hz))}
 for(const c of candidates){c.eligible=confirmed.has(c.hz);c.confidence=c.eligible?'stronger heuristic evidence':'ambiguous musical/interference line';c.cause=c.eligible?'possible mains-like harmonic interference':'persistent line; may be musical';}
 progress(1);return {rows,median,levels:{p20:quant(levels,.2),p80:quant(levels,.8)},variation,candidates,modulation:mod,stereoModulation:stereo,activeWindows:count,sub20:all?sub/all:0,meanLow:Array.from(meanLow,x=>x/Math.max(1,count)),lineEnergy:Object.fromEntries([...lineEnergy].map(([k,v])=>[k,v/Math.max(1,count)])),rms:db(sq/Math.max(1,nAll)),peak:db(peak*peak),stereoCorrelation:ch===2&&ll*rr>0?lr/Math.sqrt(ll*rr):null};
}
const PRESETS={natural:[35,30,25,15,20,10,25,35,15,20,90],sleep:[65,65,45,20,50,30,45,65,50,55,80],warm:[45,40,35,45,25,15,30,45,20,25,90],piano:[45,55,30,25,30,20,40,50,30,30,95],bansuri:[45,45,15,20,25,15,40,45,25,25,95],spa:[55,50,40,30,40,25,40,60,35,40,85],studio:[30,25,25,15,20,10,25,30,10,20,95],maximum:[85,90,55,15,35,25,85,65,25,35,75],custom:[35,30,25,15,20,10,25,35,15,20,90]};
const TKEYS=['smooth','high','bass','warmth','dynamic','transient','resonance','transition','opening','consistency','detail'];
function plan(a,s,rate,automatic=true){
 const rows=a.rows, t=s.tone||{},v=s.vibration||{},get=(o,k,d)=>clamp(Number.isFinite(+o[k])?+o[k]:d,0,100)/100;
 const toneOn=t.enabled!==false,vibOn=v.enabled!==false,detail=get(t,'detail',90),strength=get(t,'smooth',35);
 const weights=[get(t,'bass',25),get(t,'bass',25),get(t,'bass',25)*.5,strength*.5,get(t,'high',30),(get(t,'high',30)+get(t,'resonance',25))/2,(get(t,'high',30)+get(t,'resonance',25))/2],limit=(1+2*strength)*(1-.45*detail);
 const gains=rows.map((r,i)=>{const b=BANDS.map((_,k)=>toneOn&&r.bands&&r.bands[k]>-28?-Math.min(limit,Math.max(0,r.bands[k]-a.median[k]-5)*.22)*weights[k]:0);let level=toneOn&&r.bands?-Math.min(3,Math.max(0,r.rms-a.levels.p80-4)*.25)*(get(t,'dynamic',20)+get(t,'consistency',20))/2:0;if(!automatic&&toneOn){b[2]+=get(t,'warmth',15)*1.2;level-=get(t,'opening',15)*1.5*Math.max(0,1-i/8)}return [...b,level]});
 if(automatic)for(let k=0;k<8;k++)if(gains.filter(x=>x[k]<-.15).length<2)gains.forEach(x=>x[k]=0);
 const filters=[];
 for(let k=0;k<7;k++){const [lo,hi]=BANDS[k],f=Math.sqrt(lo*hi);if(f>=rate*.44||!gains.some(x=>Math.abs(x[k])>.08))continue;filters.push({f,q:Math.max(.3,f/(hi-lo)),values:gains.map(x=>x[k])})}
 const hum=[];
 if(vibOn)for(const c of a.candidates){if(!c.eligible||c.hz>=rate*.44)continue;let depth=12*get(v,'overall',55)*get(v,'hum',75)*(1-.35*get(v,'preserve',95));if(c.hz<100)depth*=get(v,'low',55);if(depth<.25)continue;const vals=new Array(rows.length).fill(0);for(const [lo,hi] of c.intervals)for(let i=lo;i<hi;i++)vals[i]=-depth;hum.push({hz:c.hz,depthDb:+depth.toFixed(2),intervals:c.intervals});filters.push({f:c.hz,q:c.hz/2.5,values:vals});if(hum.length>=8)break}
 return {filters,level:gains.map(x=>x[7]),hum,rumble:vibOn&&get(v,'low',55)>0&&a.sub20>.03,transition:get(t,'transition',35),transient:!automatic&&toneOn?get(t,'transient',10):0,applied:filters.length>0||gains.some(x=>Math.abs(x[7])>.08)||vibOn&&get(v,'low',55)>0&&a.sub20>.03};
}
function verify(a,b,p){
 const fail=[],measurements=[];for(let k=0;k<7;k++){
 if(a.median[k]<=-28||b.median[k]-a.median[k]>=-4)continue;
 const [lo,hi]=BANDS[k],targets=p.hum.filter(x=>x.hz>=lo&&x.hz<hi);
 if(k>=3||!targets.length){fail.push('Excessive loss in musical band '+(k+1));continue}
 // Compare each active window's non-target energy in this band, excluding only ±4 Hz around supported hum.
 const delta=[];for(let i=0;i<a.rows.length;i++){const x=a.rows[i],y=b.rows[i];if(!x.lowBands||!y?.lowBands)continue;const protectedBand=row=>Math.max(0,row.lowBands[k]-targets.reduce((sum,c)=>sum+(row.lineParts[c.hz]?.[k]||0),0));const v=protectedBand(x),u=protectedBand(y);if(v>.0005)delta.push(db((u+1e-20)/(v+1e-20)))}
 if(delta.length&&(quant(delta,.1)<-3||quant(delta,.5)<-2)){fail.push('Excessive loss outside targeted lines in band '+(k+1))}
 else measurements.push({band:k+1,protectedWindows:delta.length,protectedP10Db:delta.length?+quant(delta,.1).toFixed(2):null,note:'Target lines excluded from band check; other partial checks retained'});
 }
 const old=a.levels.p80-a.levels.p20,now=b.levels.p80-b.levels.p20;if(Math.abs(now-old)>3)fail.push('Dynamic spread changed excessively');
 if(a.stereoCorrelation!==null&&b.stereoCorrelation!==null&&Math.abs(a.stereoCorrelation-b.stereoCorrelation)>.12)fail.push('Stereo correlation changed excessively');
 if(p.rumble&&b.sub20>a.sub20*.85)fail.push('Subsonic energy did not improve');
 const mask=new Set();for(const c of p.hum){const f=c.hz,delta=db((b.lineEnergy[f]+1e-20)/(a.lineEnergy[f]+1e-20));measurements.push({hz:f,relativeChangeDb:+delta.toFixed(2)});if(delta>-.10)fail.push(f+' Hz line did not improve');for(let k=f-10;k<=f+10;k++)mask.add(k)}
 const aa=a.meanLow,bb=b.meanLow;let sa=0,sb=0;for(let i=20;i<aa.length;i++)if(!mask.has(i)){sa+=aa[i];sb+=bb[i]}const deltas=[];if(sa>0&&sb>0)for(let i=20;i<aa.length;i++)if(!mask.has(i)&&aa[i]/sa>.0005)deltas.push(db((bb[i]/sb+1e-20)/(aa[i]/sa+1e-20)));if(deltas.length&&(quant(deltas,.1)<-3||Math.min(...deltas)<-6))fail.push('Off-target low-frequency musical partials changed excessively');
 return {failures:fail,measurements};
}
function baseSettings(s){return {...s,noise:0,harsh:0,warmth:0,dynamics:0,stereo:100,bass:0,mid:0,treble:0,rumble:false,autoBalance:false,normalize:false,balance:0,volumeDb:0,fadeIn:0,fadeOut:0,retune:false,humRoot:0,...Object.fromEntries(BANDS.map((_,i)=>['band'+i,0]))}}
function excerpt(source,start,seconds=30){const offset=Math.max(0,Math.min(source.frames-1,Math.round(start*source.rate))),frames=Math.min(source.frames-offset,Math.round(seconds*source.rate));return {rate:source.rate,ch:source.ch,frames,duration:frames/source.rate,get:(i,n)=>source.get(offset+i,n)}}
async function enhance(source,s,process,readWav,progress,check,automatic=true){
 let report={version:'browser-v2.3.1',mode:automatic?'automatic':'manual adaptive',limitations:['Heuristic interference detection, not instrument classification.','Pitch, vibrato, phase and dereverberation are not reconstructed.','Spectral checks are not proof of artistic fidelity.','Sample peak only; no true-peak/LUFS certification.'],attempts:[]};
 let a=await analyse(source,p=>progress(p*22,'Scanning complete recording'),check),p=plan(a,s,source.rate,automatic);report.diagnostics={candidates:a.candidates,modulation:a.modulation,stereoModulation:a.stereoModulation,activeWindows:a.activeWindows,sub20:a.sub20};
 // Keep the reference neutral, but retain the user's mix across all automatic retries.
 let base={...s,retune:false};
 if(automatic) base.humRoot=0; // Only use measured hum lines in automatic mode.
 let candidates=[p];if(automatic&&p.hum.length)candidates.push({...p,filters:p.filters.filter(f=>!p.hum.some(c=>c.hz===f.f)),hum:[]});if(automatic)candidates.push({filters:[],level:[],hum:[],rumble:false,applied:false});
 let result=null;
 for(let i=0;i<candidates.length;i++){
  check();const q=candidates[i],lo=22+i*78/candidates.length,span=78/candidates.length;
  try{
   result=await process(source,{...base,rumble:base.rumble||q.rumble,rumbleHz:q.rumble?18:base.rumbleHz,adaptivePlan:q},(n,msg)=>progress(lo+n/100*span*.72,msg),check);
   const decoded=result.pcmSource||await readWav(result.file),b=await analyse(decoded,n=>progress(lo+span*(.72+.27*n),'Checking retained spectral detail'),check),verification=verify(a,b,q);
   if(result.frames!==source.frames||result.rate!==source.rate||result.ch!==source.ch)verification.failures.push('Duration or audio format changed');
   report.attempts.push({hum:q.hum,rumble:q.rumble,filterCount:q.filters.length,verification});
   if(!automatic||!verification.failures.length){report.verificationSource=result.pcmSource?'streamed enhanced PCM before lossy encoding':'decoded WAV';report.retained={hum:q.hum,rumble:q.rumble,filterCount:q.filters.length,rollback:i>0,passed:!verification.failures.length};result.adaptiveReport=report;progress(100,'Verification complete');return result}
   await result.remove();result=null;
  }catch(e){if(result){await result.remove();result=null}check();report.attempts.push({error:String(e.message)});if(i===candidates.length-1)throw e}
 }
 throw Error('No candidate passed technical verification; original remains unchanged.');
}
const api={analyse,plan,verify,enhance,excerpt,baseSettings,PRESETS,TKEYS,BANDS};if(typeof window!=='undefined')window.AuralunaAdaptive=api;
})();
