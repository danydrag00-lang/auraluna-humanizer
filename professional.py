"""Content-aware conservative restoration; no note reconstruction or artistic scores."""
import math, subprocess, shutil
import numpy as np
import tone_smoothing as tone
import vibration_removal as vib


def scan(job, path, info, update, lock, phase, lo, hi, start=0, length=None, collect_tone=False, collect_vibration=False):
    """Decode every sample in bounded windows. FFT is a diagnostic, not an instrument classifier."""
    rate=min(info['rate'],48000); ch=info['channels']; block=rate
    total=0; energy=np.zeros(ch); cross=0.; peak=0.; clip=0; sub=0.; spectral=0.; high=0.; suspect=[]; quiet=0; windows=0
    win=np.hanning(block)[:,None]; hz=np.fft.rfftfreq(block,1/rate)
    rows=[]; detector=vib.Analyzer(rate) if collect_vibration else None
    args=['ffmpeg','-v','error','-xerror','-nostdin']+(['-ss',str(start)] if start else [])+['-i',str(path),'-map','0:a:0','-vn','-sn','-dn']+(['-t',str(length)] if length is not None else [])+['-ar',str(rate),'-ac',str(ch),'-f','f32le','pipe:1']
    update(job,phase=phase,progress=lo)
    with lock:
        if job.get('cancel'): raise InterruptedError('Cancelled')
        p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL); job['proc']=p
    try:
        while True:
            if job.get('cancel'): raise InterruptedError('Cancelled')
            raw=p.stdout.read(block*ch*4)
            if not raw: break
            if len(raw)%(ch*4): raise RuntimeError('Truncated decoded PCM')
            x=np.frombuffer(raw,dtype='<f4').reshape(-1,ch).astype(np.float64); n=len(x)
            if not np.isfinite(x).all(): raise RuntimeError('Non-finite decoded audio')
            e=np.sum(x*x,axis=0); energy+=e; peak=max(peak,float(np.max(np.abs(x))))
            if ch==2: cross+=float(np.sum(x[:,0]*x[:,1]))
            hits=int(np.count_nonzero(np.abs(x)>=.999)); clip+=hits
            padded=np.zeros((block,ch)); padded[:n]=x; power=np.abs(np.fft.rfft(padded*win,axis=0))**2
            ptotal=float(power.sum()); plow=float(power[hz<20].sum()); phigh=float(power[hz>=min(6000,rate*.4)].sum())
            sub+=plow; spectral+=ptotal; high+=phigh; windows+=1
            rms=float(np.sqrt(e.sum()/(n*ch)))
            if rms<1e-4: quiet+=1
            if collect_tone:rows.append([20*math.log10(max(rms,1e-12))]+[10*math.log10(max(v/max(ptotal,1e-30),1e-12)) for v in tone.band_power(power,hz)])
            if detector is not None:detector.add(x,power,total/rate)
            # Candidate intervals are diagnostics only, not confirmed artistic defects.
            flags=[]
            if hits: flags.append('near_full_scale_samples')
            if ptotal>0 and plow/ptotal>.03 and rms>1e-4: flags.append('sub_20_hz_energy')
            if flags and len(suspect)<3000: suspect.append({'start':round(total/rate,3),'end':round((total+n)/rate,3),'indicators':flags})
            total+=n
            if windows%4==0: update(job,progress=round(lo+(hi-lo)*min(1,total/max(1,(length if length is not None else info['duration'])*rate)),2))
        if p.wait(): raise RuntimeError('Full-track decode failed')
        if job.get('cancel'): raise InterruptedError('Cancelled')
    finally:
        if p.poll() is None: p.kill(); p.wait()
        p.stdout.close()
        with lock: job.pop('proc',None)
    if not total: raise RuntimeError('Empty decoded audio')
    def db(v): return 20*math.log10(v) if v>0 else None
    rms=math.sqrt(float(energy.sum())/(total*ch)); corr=None; imbalance=None
    if ch==2 and min(energy)>0:
        corr=max(-1.,min(1.,cross/math.sqrt(float(energy[0]*energy[1])))); imbalance=db(math.sqrt(float(energy[0]/energy[1])))
    update(job,progress=hi)
    vibration,spectrum=detector.finish() if detector is not None else ({},None)
    return dict(vibration=vibration,vibration_spectrum=spectrum,frames=total,analysis_rate=rate,duration=total/rate,rms=db(rms),sample_peak=db(peak),near_full_scale_samples=clip,sub20_fraction=sub/spectral if spectral else 0.,high_band_fraction=high/spectral if spectral else 0.,stereo_correlation=corr,channel_imbalance_db=imbalance,quiet_windows=quiet,windows=windows,defect_indicators=suspect,indicator_map_capped=len(suspect)==3000,tone_profile=tone.profile(rows),tone_rows=rows)


def plan(a,loud):
    # Subsonic energy is a measurable indicator; do not assume it is unintended.
    # Never automatically gate hiss, nature ambience, note tails, or EQ based on genre guesses.
    chain=[]; reasons=[]
    if a['sub20_fraction']>.03:
        chain.append('highpass=f=18:p=2'); reasons.append('Trial 18 Hz subsonic reduction; full-track validation and rollback required.')
    else: reasons.append('No strong subsonic indicator: preserve original spectrum.')
    if a['near_full_scale_samples']: reasons.append('Near-full-scale samples detected; clipping damage not established. No automatic waveform reconstruction.')
    target=loud['lufs'] if loud['lufs'] is not None and -22<=loud['lufs']<=-18 else -20.
    reasons.append('Protect ambience and transients; no automatic denoising or compression without reliable evidence.')
    return chain,target,reasons


def verify(source, measured, loud, expected_rate, info, peak=-2., codec='wav'):
    failures=[]
    tol=.15 if codec=='m4a' else .01
    if abs(source['duration']-measured['duration'])>tol: failures.append('decoded duration mismatch')
    if info['rate']!=expected_rate or info['channels']!=source['channels']: failures.append('sample rate/channel mismatch')
    if loud['peak'] is None or loud['peak']>peak+.01: failures.append('true-peak ceiling not verified')
    if measured['near_full_scale_samples']>0: failures.append('near-full-scale samples remain')
    if measured['rms'] is None: failures.append('silent output')
    if source['stereo_correlation'] is not None and measured['stereo_correlation'] is not None and abs(source['stereo_correlation']-measured['stereo_correlation'])>.12: failures.append('large stereo correlation change')
    return failures


def render_auto(job, track, folder, ff, measure, probe, update, gain_for, lock, smoothing=None, vibration=None):
    src=track['path']; info=track['info']; dur=info['duration']; rate=info['rate']; ch=info['channels']; peak=-2.
    if dur>14400.5: raise ValueError('Automatic mode supports up to four hours.')
    need=int(dur*rate*ch*3+dur*32000+64*1024**2)
    if shutil.disk_usage(folder).free<need: raise RuntimeError('Insufficient disk space for canonical WAV and M4A.')
    venabled=bool(vibration and vibration['enabled']); tenabled=bool(smoothing and smoothing['enabled'])
    a=scan(job,src,info,update,lock,'Analysing complete source',0,12,collect_tone=tenabled or venabled,collect_vibration=venabled); a['channels']=ch
    rows=a.pop('tone_rows'); original_spectrum=a.pop('vibration_spectrum')
    loud=measure(job,src,[],dur,0,None,'Measuring original LUFS and true peak',12,23)
    if loud['lufs'] is None or loud['peak'] is None: raise RuntimeError('Source loudness is unavailable or silent.')
    chain,target,reasons=plan(a,loud); tone_report={'applied':False,'reason':'Smoothing not enabled.'}
    if smoothing and smoothing['enabled']:
        tf,tone_report=tone.build(rows,rate,smoothing,folder/'tone_commands.txt',automatic=True)
        chain+=tf
        reasons.append('Adaptive tone smoothing: '+('trial candidate; independently check spectrum and dynamics.' if tf else tone_report.get('reason','No corrections.')))
    vf=[]; vibration_report={'applied':False,'reason':'Disabled'}
    if venabled:
        vf,vibration_report=vib.build(a['vibration'],rate,vibration,folder/'vibration_commands.txt',True)
        reasons.append('Vibration removal: '+('trial narrow-line corrections; independently verify reduction and spectral preservation.' if vf else 'No sufficiently supported interference; ambiguous resonance retained.'))
    attempts=[]; wav=folder/'restored.wav'; m4a=folder/'restored.m4a'
    candidates=[]
    for candidate in [chain+vf,chain,[]]:
        if candidate not in candidates:candidates.append(candidate)
    for i,f in enumerate(candidates):
        span=50/len(candidates);base=23+i*span
        uses_vib=bool(vf and all(v in f for v in vf)); uses_tone=bool(tone_report['applied'] and any('tone_commands.txt' in x or '@tone' in x for x in f))
        try:
            b=measure(job,src,f,dur,0,None,'Measuring candidate',base,base+span*.25) if f else loud
            gain=gain_for(b,target,peak,.25)
            ff(job,src,f+[f'volume={gain:.6f}dB'],wav,dur,phase='Rendering canonical 24-bit WAV',lo=base+span*.25,hi=base+span*.6,codec=['-ar',str(rate),'-c:a','pcm_s24le','-rf64','auto'])
        except RuntimeError as exc:
            if not f:raise
            attempts.append({'filters':f,'failures':[str(exc)],'vibration_trial':uses_vib});continue
        wi=probe(wav); w=scan(job,wav,wi,update,lock,'Independently decoding WAV',base+span*.6,base+span*.83,collect_tone=tenabled or venabled,collect_vibration=uses_vib);w.pop('tone_rows',None);candidate_spectrum=w.pop('vibration_spectrum')
        wl=measure(job,wav,[],dur,0,None,'Independently measuring WAV true peak',base+span*.83,base+span)
        fail=verify(a,w,wl,rate,wi,peak)
        if any(x.startswith('highpass=') for x in f) and w['sub20_fraction']>a['sub20_fraction']*.85: fail.append('subsonic indicator did not improve sufficiently')
        if uses_tone or uses_vib:fail.extend(tone.fidelity(a,w))
        vmetrics=[]
        if uses_vib:
            vfails,vmetrics=vib.verify(original_spectrum,candidate_spectrum,vibration_report['corrections']);fail.extend(vfails)
        attempts.append({'filters':f,'gain_db':gain,'measurements':wl,'failures':fail,'vibration_trial':uses_vib,'vibration_metrics':vmetrics})
        if not fail: break
    else: raise RuntimeError('No WAV candidate passed: '+str(attempts))
    tone_report['retained']=uses_tone;tone_report['rolled_back']=bool(tone_report['applied'] and not uses_tone)
    vibration_report['retained']=uses_vib;vibration_report['rolled_back']=bool(vf and not uses_vib)
    vibration_report['verification']=next((a.get('vibration_metrics',[]) for a in reversed(attempts) if a.get('vibration_trial')),[])
    if vibration_report['rolled_back']:reasons.append('Vibration correction rejected: best verified non-vibration version retained.')
    (folder/'vibration_commands.txt').unlink(missing_ok=True)
    if tone_report['rolled_back']:reasons.append('Smoothing candidate rejected; original-spectrum fallback retained.')
    (folder/'tone_commands.txt').unlink(missing_ok=True)
    # Encode AAC from the canonical master, never from independently restored source sections.
    ar=min(rate,48000); mfail=[]; mg=0.
    for i in range(3):
        ff(job,wav,[f'volume={mg:.6f}dB'] if mg else [],m4a,dur,phase='Encoding AAC from verified WAV',lo=73+i*9,hi=77+i*9,codec=['-ar',str(ar),'-c:a','aac','-b:a','256k'])
        mi=probe(m4a); m=scan(job,m4a,mi,update,lock,'Independently decoding M4A',77+i*9,79+i*9);m.pop('vibration_spectrum',None)
        ml=measure(job,m4a,[],dur,0,None,'Verifying M4A true peak',79+i*9,82+i*9)
        mfail=verify(a,m,ml,ar,mi,peak,'m4a')
        if not mfail: break
        if ml['peak'] is not None and ml['peak']>peak: mg-=ml['peak']-peak+.2
        else: break
    if mfail: raise RuntimeError('M4A failed independent validation: '+', '.join(mfail))
    return dict(original=loud,processed=b,export=wl,m4a=ml,gain=gain,target=target,ceiling=peak,duration=w['duration'],rate=rate,channels=ch,peak_pass=True,files=[wav.name,m4a.name],analysis=a,wav_analysis=w,m4a_analysis=m,plan=reasons,attempts=attempts,m4a_gain_db=mg,tone_smoothing=tone_report,vibration_removal=vibration_report,qa='Technical checks passed; artistic quality and note preservation require listening. No instrument classification or neural reconstruction.')
