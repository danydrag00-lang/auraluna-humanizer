"""Measured, conservative tone automation. No pitch or instrument reconstruction."""
import math
import numpy as np

BANDS=[(20,60),(60,250),(250,500),(500,2000),(2000,4000),(4000,6000),(6000,20000)]
NAMES=['Sub-bass','Bass','Low midrange','Midrange','Upper midrange','Presence','Brilliance']
CONTROLS=('smooth','high','bass','warmth','dynamic','transient','resonance','transition','opening','consistency','detail')
PRESETS={
 'natural':[35,30,25,15,20,10,25,35,15,20,90],
 'sleep':[65,65,45,20,50,30,45,65,50,55,80],
 'warm':[45,40,35,45,25,15,30,45,20,25,90],
 'piano':[45,55,30,25,30,20,40,50,30,30,95],
 'bansuri':[45,45,15,20,25,15,40,45,25,25,95],
 'spa':[55,50,40,30,40,25,40,60,35,40,85],
 'studio':[30,25,25,15,20,10,25,30,10,20,95],
 'maximum':[85,90,55,15,35,25,85,65,25,35,75],
 'custom':[35,30,25,15,20,10,25,35,15,20,90],
}
def settings(raw):
    raw=raw if isinstance(raw,dict) else {}
    preset=raw.get('preset','natural')
    if preset not in PRESETS:raise ValueError('Invalid smoothing preset.')
    def bounded(v,lo,hi):
        v=float(v)
        if not math.isfinite(v):raise ValueError('Non-finite smoothing setting.')
        return max(lo,min(hi,v))
    values={k:bounded(raw.get(k,v),0,100) for k,v in zip(CONTROLS,PRESETS[preset])}
    bands=raw.get('bands',[0]*7)
    if not isinstance(bands,list) or len(bands)!=7:raise ValueError('Seven frequency gains required.')
    return dict(values,enabled=raw.get('enabled') is True,preset=preset,bands=[bounded(v,-6,3) for v in bands])

def band_power(power,hz):
    return [float(power[(hz>=a)&(hz<b)].sum()) for a,b in BANDS]

def profile(rows):
    """rows: RMS dB and 7 relative band energy values in dB, one per second."""
    arr=np.asarray(rows,dtype=float)
    if not len(arr):return {}
    active=arr[arr[:,0]>-65]
    if not len(active):return {}
    return {'active_windows':len(active),'band_median_db':np.median(active[:,1:],axis=0).tolist(),
            'band_p90_db':np.percentile(active[:,1:],90,axis=0).tolist(),
            'rms_p20_db':float(np.percentile(active[:,0],20)),
            'rms_p80_db':float(np.percentile(active[:,0],80))}

def build(rows, rate, s, path, automatic=False):
    """Build one continuous FFmpeg filter graph. Commands never splice samples.
    Dynamic cuts are relative to recording's own distribution, not genre guesses.
    A raised note can be intentional: only mild, broad reductions are proposed.
    """
    stats=profile(rows)
    if not stats or not s['enabled']:return [],{'applied':False,'reason':'Disabled or insufficient active signal.'}
    x=np.asarray(rows,dtype=float); base=np.array(stats['band_median_db'])
    detail=s['detail']/100
    strength=s['smooth']/100
    limit=(1.0+2.0*strength)*(1-.45*detail)
    weights=np.array([s['bass'],s['bass'],s['bass']*.5,s['smooth']*.5,s['high'],(s['high']+s['resonance'])/2,(s['high']+s['resonance'])/2])/100
    excess=np.maximum(0,x[:,1:]-base-5)
    # Ignore tiny bands and silent sections. Do not target an isolated note by pitch.
    active=(x[:,0]>-65)[:,None] & (x[:,1:]>-28)
    cuts=-np.minimum(limit,np.maximum(0,excess*.22))*weights*active
    if automatic:
        # Clean/steady bands get no filter. Require at least two outlier windows.
        cuts[:,np.count_nonzero(cuts<-.15,axis=0)<2]=0
        static=np.zeros(7)
    else:
        static=np.asarray(s['bands'],dtype=float)
        static[2]+=s['warmth']*.012
        static[0]-=s['bass']*.008
    # Gentle one-sided levelling, no boosting silence; only relative loud outliers.
    level=-np.minimum(3.,np.maximum(0,x[:,0]-stats['rms_p80_db']-4)*.25)*(s['dynamic']+s['consistency'])/200
    if automatic and np.count_nonzero(level<-.15)<2:level[:]=0
    if not automatic and s['opening']>0:
        level-=s['opening']/100*1.5*np.maximum(0,1-np.arange(len(x))/8)
    values=np.column_stack((cuts+static,level))
    values=np.clip(values,-6,3)
    # Bound the rate of gain change; interpolate four times per second.
    step=.25*(1-.65*s['transition']/100)
    last=values[0].copy(); lines=[]; maximum=np.zeros(8)
    used=np.any(np.abs(values)>.08,axis=0)
    usable=[i for i,(a,b) in enumerate(BANDS) if math.sqrt(a*b)<rate*.43 and used[i]]
    if not usable and not used[7] and (automatic or s['transient']==0):
        return [],{'applied':False,'reason':'No sustained tonal or level outlier warrants correction.','profile':stats}
    for i,target in enumerate(values):
        for q in range(4):
            last+=np.clip(target-last,-step,step)
            timestamp=i+q/4
            cmds=[f'equalizer@tone{k} gain {last[k]:.4f}' for k in usable]
            if used[7]:cmds.append(f'volume@tonelevel volume {10**(last[7]/20):.8f}')
            if cmds:lines.append(f'{timestamp:.3f} '+', '.join(cmds)+';')
            maximum=np.maximum(maximum,np.abs(last))
    chain=[]
    if lines:
        # tempfile paths are generated locally; escape FFmpeg option separators.
        safe=str(path).replace('\\','\\\\').replace("'", "'\\''").replace(':','\\:')
        path.write_text('\n'.join(lines),encoding='utf-8')
        chain=['asendcmd=f='+safe]
        for k in usable:
            a,b=BANDS[k]; center=math.sqrt(a*b); q=max(.3,center/(b-a))
            chain.append(f'equalizer@tone{k}=f={center:.4f}:t=q:w={q:.5f}:g={values[0,k]:.4f}')
        if used[7]:chain.append(f'volume@tonelevel=volume={10**(values[0,7]/20):.8f}')
    if not automatic and s['transient']>0:
        # Optional mild parallel peak compressor. Not a note attack detector.
        mix=s['transient']/100*.3
        chain.append(f'acompressor=threshold=0.25:ratio=1.35:attack=12:release=350:mix={mix:.4f}:link=maximum:detection=peak')
    return chain,{'applied':bool(chain),'profile':stats,'bands':NAMES,'max_change_db':maximum[:7].round(2).tolist(),'max_level_change_db':round(float(maximum[7]),2),'pitch_correction':'Disabled: mixed audio has no verified note/stem mapping.','instrument_hint':s['preset'],'note':'Time-varying broad-band EQ and linked gain; no note reconstruction or automatic instrument identification.'}

def fidelity(before,after):
    a=before.get('tone_profile',{});b=after.get('tone_profile',{})
    if not a or not b:return []
    delta=np.array(b['band_median_db'])-np.array(a['band_median_db'])
    significant=np.array(a['band_median_db'])>-28
    errors=[]
    if np.any(delta[significant]<-4):errors.append('excessive relative energy loss in an active musical band')
    old=a['rms_p80_db']-a['rms_p20_db'];new=b['rms_p80_db']-b['rms_p20_db']
    if new<old-3:errors.append('excessive reduction of natural dynamic spread')
    if new>old+3:errors.append('excessive increase in dynamic spread')
    return errors
