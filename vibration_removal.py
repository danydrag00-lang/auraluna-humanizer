"""Bounded full-track diagnostics and frequency-selective restoration.
Scores are evidence heuristics, not calibrated probabilities or instrument labels."""
import math
import numpy as np

DEFAULTS=dict(overall=55,low=55,high=35,metallic=35,hum=75,ringing=35,preserve=95)
MAINS=tuple(sorted(set([n*f for f in (50,60) for n in range(1,7)])))

def settings(raw):
    if not isinstance(raw,dict):raise ValueError('Invalid vibration settings')
    out={'enabled':raw.get('enabled') is True,'review_lines':raw.get('review_lines') is True}
    for k,v in DEFAULTS.items():
        n=float(raw.get(k,v))
        if not math.isfinite(n):raise ValueError('Non-finite vibration setting')
        out[k]=max(0,min(100,n))
    return out

def spans(indices,offset=0):
    result=[]
    for n in indices:
        n=int(n)+offset
        if result and n==result[-1][1]:result[-1][1]=n+1
        else:result.append([n,n+1])
    return result

class Analyzer:
    def __init__(self,rate):
        self.rate=rate;self.windows=0;self.active=[];self.level=[];self.lines={}
        self.spectrum=np.zeros(rate//2+1);self.mod=[];self.stereo=[]
        self.sub=[];self.max_reports=300
    def add(self,x,power,start):
        # Existing FFT uses one-second Hann windows; bins are 1 Hz.
        spec=power.sum(axis=1);total=float(spec.sum())
        idx=self.windows;self.windows+=1
        rms=float(np.sqrt(np.mean(x*x)))
        if len(x)<self.rate//2 or rms<1e-5 or total<=1e-20:return
        self.active.append(idx);self.level.append(20*math.log10(rms))
        self.spectrum+=spec/total
        self.sub.append(float(spec[:20].sum()/total))
        # Mains families are examined explicitly, even if quieter than musical partials.
        # Other prominent narrow lines are recorded as ambiguous candidates.
        peak=np.flatnonzero((spec[1:-1]>spec[:-2])&(spec[1:-1]>spec[2:]))+1
        peak=peak[(peak>=20)&(peak<min(12000,len(spec)-12))]
        if len(peak)>20:peak=peak[np.argpartition(spec[peak],-20)[-20:]]
        bins=set(int(k) for k in peak)
        bins.update(k for k in MAINS if k<len(spec)-12)
        for k in bins:
            if k<12 or k+12>=len(spec):continue
            center=float(spec[k-1:k+2].sum())
            floor=float(np.median(np.r_[spec[k-12:k-4],spec[k+5:k+13]]))*3
            ratio=center/total; prominence=10*math.log10((center+1e-30)/(floor+1e-30))
            if ratio<.00015 or ratio>.16 or prominence<18:continue
            # Require narrow concentration; broad natural resonance is not classified as hum.
            if center<.80*float(spec[k-4:k+5].sum()):continue
            self.lines.setdefault(k,[]).append((idx,ratio,prominence))
        # 10 ms envelope analysis detects periodic amplitude modulation, not its cause.
        hop=max(1,self.rate//100);n=len(x)//hop
        if n>=80:
            frames=x[:n*hop].reshape(n,hop,-1)
            env=np.sqrt(np.mean(frames*frames,axis=1))
            def periodic(v):
                avg=float(np.mean(v))
                if avg<1e-6:return None
                v=(v-avg)*np.hanning(n); pp=np.abs(np.fft.rfft(v))**2
                freq=np.fft.rfftfreq(n,hop/self.rate); ids=np.flatnonzero((freq>=2)&(freq<=18))
                if not len(ids):return None
                k=ids[np.argmax(pp[ids])]
                frac=float(pp[max(1,k-1):k+2].sum()/max(1e-30,pp[1:].sum()))
                depth=float(np.std(v)/avg)
                if frac>.60 and depth>.025:return [round(float(freq[k]),2),round(depth,3),round(frac,3)]
            hit=periodic(env.mean(axis=1))
            if hit and len(self.mod)<self.max_reports:self.mod.append({'start':round(start,3),'end':round(start+len(x)/self.rate,3),'rate_hz':hit[0],'relative_depth':hit[1],'periodicity':hit[2]})
            if x.shape[1]==2:
                balance=(env[:,0]-env[:,1])/(env[:,0]+env[:,1]+1e-9)
                hit=periodic(balance+1.01)
                if hit and len(self.stereo)<self.max_reports:self.stereo.append({'start':round(start,3),'end':round(start+len(x)/self.rate,3),'rate_hz':hit[0],'relative_depth':hit[1],'periodicity':hit[2]})
    def finish(self):
        count=len(self.active);candidates=[]
        quiet=set()
        if count:
            threshold=float(np.percentile(self.level,35))
            quiet={k for k,v in zip(self.active,self.level) if v<=threshold}
        for f,events in self.lines.items():
            coverage=len(events)/max(1,count)
            if len(events)<8 or coverage<.35:continue
            qs=sum(e[0] in quiet for e in events)/max(1,len(quiet))
            ratios=np.array([e[1] for e in events])
            candidate=dict(frequency_hz=f,coverage=round(coverage,3),quiet_coverage=round(qs,3),median_energy_fraction=round(float(np.median(ratios)),7),median_prominence_db=round(float(np.median([e[2] for e in events])),2),intervals_seconds=spans([e[0] for e in events])[:self.max_reports])
            candidate['intervals_capped']=len(spans([e[0] for e in events]))>self.max_reports
            candidates.append(candidate)
        # Multiple persistent 50/60 Hz family members plus quieter-window persistence.
        # A sustained musical bass can still imitate this pattern; preserve by default
        # when the recording does not show enough independent level variation.
        byf={a['frequency_hz']:a for a in candidates}
        variation=float(np.percentile(self.level,85)-np.percentile(self.level,15)) if count else 0.
        families=[]
        for root in (50,60):
            f=[byf[k*root] for k in range(1,7) if k*root in byf and byf[k*root]['coverage']>=.65 and byf[k*root]['quiet_coverage']>=.6 and byf[k*root]['median_energy_fraction']<.08]
            if len(f)>=2 and any(a['frequency_hz']==root for a in f) and variation>=2.5:families.append(f)
        confirmed={a['frequency_hz'] for f in families for a in f}
        for a in candidates:
            is_hum=a['frequency_hz'] in confirmed
            a['cause']='possible mains-like harmonic interference' if is_hum else 'persistent narrow line; may be musical sustain'
            a['confidence']='higher heuristic evidence' if is_hum else 'ambiguous'
            a['eligible_auto']=is_hum
        candidates.sort(key=lambda a:(a['eligible_auto'],a['coverage'],a['median_prominence_db']),reverse=True)
        return {'active_windows':count,'windows':self.windows,'level_variation_db':round(variation,2),'candidates':candidates[:80],'candidate_list_capped':len(candidates)>80,'modulation_indicators':self.mod,'stereo_modulation_indicators':self.stereo,'indicator_list_may_be_capped':len(self.mod)>=self.max_reports or len(self.stereo)>=self.max_reports,'sub20_fraction_mean':float(np.mean(self.sub)) if self.sub else 0.},self.spectrum/max(1,count)

def build(report,rate,s,path,automatic=True):
    result={'applied':False,'corrections':[],'diagnostics':report,'limitations':['Modulation is not proof of artificial vibrato; pitch, phase and reverb are not automatically reconstructed.','Sustained musical harmonics may resemble interference. Ambiguous lines are untouched unless manual review is explicitly enabled.']}
    if not s['enabled'] or not s['overall']:return [],result
    strength=s['overall']/100;preserve=s['preserve']/100
    selected=[]
    for a in report['candidates']:
        f=a['frequency_hz']
        if not a['eligible_auto']:
            if automatic or not s['review_lines'] or a['coverage']<.75 or a['quiet_coverage']<.7:continue
            # User-authorised review only: shallow cuts to narrow, low-energy lines.
            if a['median_energy_fraction']>.025:continue
            amount=(s['metallic']+s['ringing'])/200
            amount*=s['high']/100 if f>=1000 else s['low']/100
            depth=min(3.,3*strength*amount*(1-.5*preserve))
        else:
            amount=s['hum']/100
            if f<100:amount*=s['low']/100
            depth=12*strength*amount*(1-.35*preserve)
        if depth<.25 or f>=rate*.43:continue
        # Narrow peaking attenuation, not a zeroing notch. Width is in Hz.
        width=2.5 if f<400 else min(8.,f*.004)
        selected.append(dict(frequency_hz=f,depth_db=round(depth,3),width_hz=width,confidence=a['confidence'],intervals_seconds=a['intervals_seconds']))
        if len(selected)>=8:break
    if not selected:return [],result
    # Continuous IIR state, gentle half-second gain ramps. No time-domain splicing.
    lines=[];filters=[]
    for i,c in enumerate(selected):
        f=c['frequency_hz'];depth=c['depth_db'];width=c['width_hz']
        filters.append(f'equalizer@vib{i}=f={f}:t=h:w={width}:g=0')
        for a,b in c['intervals_seconds']:
            a=max(0,a);b=min(report['windows'],b)
            if b-a<1:continue
            for time,gain in [(a,0),(a+.25,-depth*.5),(a+.5,-depth),(max(a+.5,b-.5),-depth),(max(a+.5,b-.25),-depth*.5),(b,0)]:
                lines.append((time,i,gain))
    if not lines:return [],result
    lines.sort()
    path.write_text('\n'.join(f'{time:.3f} equalizer@vib{i} gain {g:.4f};' for time,i,g in lines),encoding='utf-8')
    safe=str(path).replace('\\','\\\\').replace("'", "'\\''").replace(':','\\:')
    result.update(applied=True,corrections=selected,method='Time-selective narrow peaking attenuation with half-second gain ramps')
    return ['asendcmd=f='+safe]+filters,result

def verify(before,after,corrections):
    """Gain-invariant spectral check. Off-target partial retention is a proxy, not a listening score."""
    failures=[];metrics=[]
    if len(before)!=len(after):return ['spectral analysis sample rate mismatch'],metrics
    keep=np.ones(len(before),dtype=bool);keep[:20]=False
    for c in corrections:
        f=c['frequency_hz'];width=c['width_hz']
        lo=max(0,int(f-max(2,width)));hi=min(len(before),int(f+max(2,width))+1)
        a=float(before[lo:hi].sum());b=float(after[lo:hi].sum())
        db=10*math.log10((b+1e-20)/(a+1e-20))
        metrics.append({'frequency_hz':f,'relative_change_db':round(db,2)})
        if db>-.10:failures.append(f'{f} Hz line did not show measurable reduction')
        margin=max(6,int(width*4));keep[max(0,f-margin):min(len(before),f+margin+1)]=False
    # Compare strong off-target partials relative to retained musical energy.
    a=before[keep];b=after[keep]
    if a.sum()>0 and b.sum()>0:
        a=a/a.sum();b=b/b.sum()
        ids=np.flatnonzero(a>max(.0005,float(a.max())*.01))
        if len(ids):
            delta=10*np.log10((b[ids]+1e-20)/(a[ids]+1e-20))
            if np.percentile(delta,10)<-3 or float(np.min(delta))<-6:failures.append('off-target musical spectral peaks lost too much relative energy')
            metrics.append({'off_target_p10_db':round(float(np.percentile(delta,10)),2),'off_target_min_db':round(float(np.min(delta)),2),'bins':len(ids)})
    return failures,metrics
