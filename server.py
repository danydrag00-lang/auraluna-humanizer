#!/usr/bin/env python3
"""Local-only music restoration studio. Python 3.9+, FFmpeg + FFprobe."""
import argparse, json, math, os, re, shutil, subprocess, tempfile, threading, uuid, webbrowser, secrets, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote

ROOT=Path(__file__).resolve().parent
WORK=Path(tempfile.mkdtemp(prefix='auraluna-humanizer-'))
TRACKS={}; JOBS={}; LOCK=threading.Lock()
MAX_BYTES=8*1024**3
SESSION=secrets.token_urlsafe(32)
PRESETS={
 'acoustic':dict(noise=18,click=0,harsh=34,warmth=24,dynamics=12,stereo=100,rumble=True,target=-20,peak=-2),
 'sleep':dict(noise=10,click=0,harsh=40,warmth=20,dynamics=8,stereo=100,rumble=True,target=-22,peak=-2),
 'restoration':dict(noise=45,click=25,harsh=45,warmth=15,dynamics=15,stereo=100,rumble=True,target=-18,peak=-2),
 'vocal':dict(noise=25,click=0,harsh=30,warmth=12,dynamics=30,stereo=100,rumble=True,target=-16,peak=-2),
 'transparent':dict(noise=0,click=0,harsh=0,warmth=0,dynamics=0,stereo=100,rumble=False,target=-18,peak=-2)}

def probe(path):
    p=subprocess.run(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,channels,codec_name,duration:format=duration','-of','json',str(path)],capture_output=True,text=True,timeout=40)
    if p.returncode: raise ValueError('Could not read this audio file. Try WAV, MP3, M4A or FLAC.')
    data=json.loads(p.stdout); streams=data.get('streams',[])
    if not streams: raise ValueError('No audio stream found.')
    s=streams[0]; dur=float(data.get('format',{}).get('duration') or s.get('duration') or 0)
    if not math.isfinite(dur) or dur<=0: raise ValueError('Audio duration could not be determined.')
    if int(s['channels']) not in (1,2): raise ValueError('Only mono or stereo audio is supported. Export a stereo mix first.')
    return dict(duration=dur,rate=int(s['sample_rate']),channels=int(s['channels']),codec=s['codec_name'])

def settings(raw):
    out={}
    for k,low,high in [('noise',0,100),('click',0,100),('harsh',0,100),('warmth',0,100),('dynamics',0,100),('stereo',60,120),('target',-30,-12),('peak',-6,-1)]:
        v=float(raw.get(k,PRESETS['acoustic'][k]));
        if not math.isfinite(v): raise ValueError('Invalid setting.')
        out[k]=max(low,min(high,v))
    out['rumble']=bool(raw.get('rumble',True))
    from tone_smoothing import settings as tone_settings
    out['smoothing']=tone_settings(raw.get('smoothing',{}))
    from vibration_removal import settings as vibration_settings
    out['vibration']=vibration_settings(raw.get('vibration',{})); return out

def filters(s, channels, rate):
    f=[]
    if s['rumble']: f.append('highpass=f=25:p=2')
    if s['click']>0: f.append(f"adeclick=t={8-6*s['click']/100:.2f}:w=45:o=75")
    if s['noise']>0: f.append(f"afftdn=nr={1+11*s['noise']/100:.2f}:nf=-55:tn=1:gs=6")
    if s['harsh']>0:
        f.append(f"equalizer=f={min(3100,rate*.24)}:t=q:w=0.9:g={-3.5*s['harsh']/100:.2f}")
        if rate>=18000: f.append(f"treble=f=6500:g={-4*s['harsh']/100:.2f}:w=0.7")
    if s['warmth']>0: f.append(f"equalizer=f=240:t=q:w=0.8:g={2.5*s['warmth']/100:.2f}")
    if s['dynamics']>0: f.append(f"acompressor=threshold=0.22:ratio={1+1.2*s['dynamics']/100:.3f}:attack=30:release=350:makeup=1:knee=2.8:mix=0.65")
    if channels==2 and s['stereo']!=100: f.append(f"stereotools=slev={s['stereo']/100:.3f}")
    return f

def update(j,**kw):
    with LOCK: j.update(kw)

def ff(j, source, chain, dest, duration, start=0, length=None, phase='Processing', lo=0, hi=100, codec=None):
    args=['ffmpeg','-hide_banner','-nostdin','-y','-v','info','-progress','pipe:1','-nostats']
    if start: args+=['-ss',str(start)]
    args+=['-i',str(source),'-map','0:a:0','-vn','-sn','-dn']
    if length is not None: args+=['-t',str(length)]
    if chain: args+=['-af',','.join(chain)]
    if dest is None: args+=['-f','null','-']
    else: args+=(codec or ['-c:a','pcm_s24le','-rf64','auto'])+[str(dest)]
    update(j,phase=phase,progress=lo)
    with tempfile.TemporaryFile(mode='w+b') as err:
        with LOCK:
            if j.get('cancel'): raise InterruptedError('Cancelled')
            p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',errors='replace'); j['proc']=p
        try:
            for line in p.stdout:
                if line.startswith('out_time_us='):
                    try: update(j,progress=round(lo+(hi-lo)*min(1,max(0,float(line.split('=')[1])/1e6/duration)),1))
                    except ValueError: pass
            rc=p.wait()
        finally:
            with LOCK: j.pop('proc',None)
        err.seek(0); log=err.read().decode('utf-8','replace')
    if j.get('cancel'): raise InterruptedError('Cancelled')
    if rc: raise RuntimeError('Audio processing failed: '+ '\n'.join(log.splitlines()[-7:])[-900:])
    update(j,progress=hi); return log

MEASURE='loudnorm=I=-20:TP=-2:LRA=15:print_format=json'
def measure(j, source, chain, duration, start, length, phase, lo, hi):
    log=ff(j,source,chain+[MEASURE],None,duration,start,length,phase,lo,hi)
    matches=re.findall(r'\{\s*"input_i"[\s\S]*?\}',log)
    if not matches: raise RuntimeError('FFmpeg did not produce loudness measurements.')
    d=json.loads(matches[-1]); out={}
    for k,key in [('lufs','input_i'),('peak','input_tp'),('range','input_lra')]:
        v=float(d[key]); out[k]=round(v,2) if math.isfinite(v) else None
    return out

def gain_for(m,target,peak,headroom=0):
    if m['lufs'] is None or m['peak'] is None: return 0
    return min(target-m['lufs'],peak-headroom-m['peak'],18)

def render(j, t, mode, s, fmt, start):
    folder=WORK/j['id']; folder.mkdir(); src=t['path']; info=t['info']; dur=info['duration']; rate=info['rate']; ch=info['channels']; f=filters(s,ch,rate)
    try:
        tone_report=None;vibration_report=None
        if mode!='auto' and (s['smoothing']['enabled'] or s['vibration']['enabled']):
            from professional import scan
            from tone_smoothing import build
            st=min(max(0,start),max(0,dur-.1)) if mode=='preview' else 0
            ln=min(30,dur-st) if mode=='preview' else None
            a_tone=scan(j,src,info,update,LOCK,'Analysing tonal balance',0,10,start=st,length=ln,collect_tone=s['smoothing']['enabled'],collect_vibration=s['vibration']['enabled'])
            if s['smoothing']['enabled']:
                tf,tone_report=build(a_tone.pop('tone_rows'),rate,s['smoothing'],folder/'tone_commands.txt');f+=tf
            if s['vibration']['enabled']:
                from vibration_removal import build as build_vibration
                vf,vibration_report=build_vibration(a_tone['vibration'],rate,s['vibration'],folder/'vibration_commands.txt',False);f+=vf
        if mode=='auto':
            try: from professional import render_auto
            except ImportError as exc: raise RuntimeError('Automatic mode requires NumPy: install requirements.txt') from exc
            result=render_auto(j,t,folder,ff,measure,probe,update,gain_for,LOCK,s['smoothing'],s['vibration'])
            update(j,result=result)
        elif mode=='preview':
            start=min(max(0,start),max(0,dur-.1)); length=min(30,dur-start)
            a=measure(j,src,[],length,start,length,'Measuring original excerpt',0,18)
            b=measure(j,src,f,length,start,length,'Measuring restored excerpt',18,42)
            # Both excerpts use the same attainable loudness target, never boost one above its peak ceiling.
            candidates=[x['lufs']+min(18,-2-x['peak']) for x in (a,b) if x['lufs'] is not None and x['peak'] is not None]
            common=min([-20]+candidates)
            ga=gain_for(a,common,-2); gb=gain_for(b,common,-2)
            codec=['-ar',str(min(rate,48000)),'-c:a','pcm_s16le']
            ff(j,src,[f'volume={ga:.5f}dB'],folder/'original.wav',length,start,length,'Rendering level-matched original',42,62,codec)
            ff(j,src,f+[f'volume={gb:.5f}dB'],folder/'cleaned.wav',length,start,length,'Rendering restored preview',62,100,codec)
            update(j,result=dict(original=a,processed=b,match=round(common,1),start=start,length=length,files=['original.wav','cleaned.wav']))
        else:
            a=measure(j,src,[],dur,0,None,'Analysing source loudness',0,20)
            b=measure(j,src,f,dur,0,None,'Measuring restoration',20,45)
            codec={'wav':['-c:a','pcm_s24le','-rf64','auto'],'mp3':['-c:a','libmp3lame','-b:a','320k'],'m4a':['-c:a','aac','-b:a','256k'],'flac':['-c:a','flac','-compression_level','5']}[fmt]
            # Lossy encoders can raise true peaks; verify the decoded output and reduce gain if necessary.
            margin=.7 if fmt in ('mp3','m4a') else .15
            g=gain_for(b,s['target'],s['peak'],margin); dest=folder/('restored.'+fmt)
            export_rate=min(rate,48000) if fmt in ('mp3','m4a') else rate
            codec=['-ar',str(export_rate)]+codec
            for attempt in range(3):
                ff(j,src,f+[f'volume={g:.5f}dB'],dest,dur,0,None,'Rendering full track' if attempt==0 else 'Correcting true peak',45,83,codec)
                c=measure(j,dest,[],dur,0,None,'Verifying decoded export',83,99)
                if c['peak'] is None or c['peak']<=s['peak']+.01: break
                g-=c['peak']-s['peak']+.2
            measured=probe(dest)
            if c['peak'] is None or c['peak']>s['peak']+.01: raise RuntimeError('Export failed true-peak verification.')
            if abs(measured['duration']-dur)>.25: raise RuntimeError('Export duration mismatch.')
            update(j,result=dict(original=a,processed=b,export=c,gain=round(g,2),target=s['target'],ceiling=s['peak'],duration=measured['duration'],rate=measured['rate'],channels=measured['channels'],peak_pass=c['peak'] is not None and c['peak']<=s['peak']+.01,files=[dest.name]))
        if mode!='auto' and tone_report is not None:
            j['result']['tone_smoothing']=tone_report
        if mode!='auto' and vibration_report is not None:
            j['result']['vibration_removal']=vibration_report
        (folder/'vibration_commands.txt').unlink(missing_ok=True)
        (folder/'tone_commands.txt').unlink(missing_ok=True)
        update(j,status='done',phase='Ready',progress=100)
    except InterruptedError: update(j,status='cancelled',phase='Cancelled'); shutil.rmtree(folder,ignore_errors=True)
    except Exception as e: update(j,status='error',phase='Failed',error=str(e)); shutil.rmtree(folder,ignore_errors=True)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,obj,status=200):
        data=json.dumps(obj,allow_nan=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
    def body(self):
        size=int(self.headers.get('Content-Length','0'))
        if not 0<size<=32768: raise ValueError('Invalid request size.')
        return json.loads(self.rfile.read(size))
    def local_host(self):
        port=self.server.server_address[1]
        return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')
    def authorised(self):
        if not self.local_host(): return False
        values=[part.strip().partition('=')[2] for part in self.headers.get('Cookie','').split(';') if part.strip().partition('=')[0]=='auraluna_session']
        return len(values)==1 and secrets.compare_digest(values[0],SESSION)
    def safe(self):
        if not self.authorised(): raise ValueError('Open the local studio in this browser to start a session.')
        if self.headers.get('X-Auraluna')!='local-studio': raise ValueError('Missing local studio header.')
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://{self.headers.get("Host")}',): raise ValueError('Cross-origin requests are not allowed.')
    def do_POST(self):
        try:
            self.safe(); path=urlparse(self.path).path
            if path=='/api/upload':
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=MAX_BYTES: raise ValueError('File must be between 1 byte and 8 GiB.')
                tid=uuid.uuid4().hex; dest=WORK/(tid+'.audio'); name=unquote(self.headers.get('X-Filename','audio'))[:200]
                try:
                    with dest.open('wb') as out:
                        remaining=size
                        while remaining:
                            chunk=self.rfile.read(min(1024*1024,remaining))
                            if not chunk: raise ValueError('Upload interrupted.')
                            out.write(chunk); remaining-=len(chunk)
                    info=probe(dest)
                    if info['duration']>14400.5: raise ValueError('Maximum recording duration: four hours.')
                except Exception: dest.unlink(missing_ok=True); raise
                TRACKS[tid]=dict(path=dest,info=info,name=name); self.send_json(dict(id=tid,name=name,**info)); return
            if path=='/api/jobs':
                d=self.body(); t=TRACKS.get(d.get('track')); mode=d.get('mode'); fmt=d.get('format','wav'); start=float(d.get('start',0))
                if not t or mode not in ('preview','export','auto') or fmt not in ('wav','mp3','m4a','flac') or not math.isfinite(start): raise ValueError('Invalid job.')
                s=settings(d.get('settings',{})); jid=uuid.uuid4().hex; j=dict(id=jid,status='running',progress=0,phase='Queued',cancel=False,track=d['track']); JOBS[jid]=j
                threading.Thread(target=render,args=(j,t,mode,s,fmt,start),daemon=True).start(); self.send_json({'id':jid}); return
            m=re.fullmatch(r'/api/jobs/([a-f0-9]{32})/cancel',path)
            if m:
                j=JOBS.get(m[1]);
                if not j: raise ValueError('Job not found.')
                with LOCK:
                    j['cancel']=True; p=j.get('proc');
                    if p and p.poll() is None: p.terminate()
                self.send_json({'ok':True}); return
            self.send_json({'error':'Not found'},404)
        except (ValueError,KeyError,TypeError,OverflowError) as e: self.send_json({'error':str(e)},400)
        except Exception as e: self.send_json({'error':str(e)},500)
    def file(self,path,ctype,download=False):
        if not path.is_file(): self.send_error(404); return
        size=path.stat().st_size; start=0; end=size-1; partial=False
        r=self.headers.get('Range')
        if r:
            m=re.fullmatch(r'bytes=(\d*)-(\d*)',r)
            if not m or not (m[1] or m[2]): self.send_error(416); return
            if not m[1]: start=max(0,size-int(m[2]))
            else: start=int(m[1]); end=min(end,int(m[2])) if m[2] else end
            if start>end or start>=size: self.send_error(416); return
            partial=True
        self.send_response(206 if partial else 200); self.send_header('Content-Type',ctype); self.send_header('Accept-Ranges','bytes'); self.send_header('Content-Length',str(end-start+1)); self.send_header('Cache-Control','no-store')
        if partial: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        if path==ROOT/'index.html': self.send_header('Set-Cookie',f'auraluna_session={SESSION}; HttpOnly; SameSite=Strict; Path=/')
        if download: self.send_header('Content-Disposition',f'attachment; filename="{path.name}"')
        self.end_headers()
        try:
            with path.open('rb') as f:
                f.seek(start); n=end-start+1
                while n:
                    b=f.read(min(n,1024*1024)); self.wfile.write(b); n-=len(b)
        except (BrokenPipeError,ConnectionResetError): pass
    def do_GET(self):
        u=urlparse(self.path); path=u.path
        if not self.local_host(): self.send_error(403); return
        if path=='/': self.file(ROOT/'index.html','text/html; charset=utf-8'); return
        if not self.authorised(): self.send_json({'error':'Local session required'},403); return
        m=re.fullmatch(r'/api/tracks/([a-f0-9]{32})',path)
        if m:
            t=TRACKS.get(m[1])
            if t:
                ct=mimetypes.guess_type(t['name'])[0] or 'application/octet-stream'
                self.file(t['path'],ct,'download=1' in u.query); return
            self.send_error(404); return
        if path=='/api/identity': self.send_json({'application':'auraluna-humanizer','edition':'professional','version':'2.2','port':self.server.server_address[1]}); return
        if path=='/api/presets': self.send_json(PRESETS); return
        m=re.fullmatch(r'/api/jobs/([a-f0-9]{32})',path)
        if m:
            with LOCK: j=JOBS.get(m[1]); data={k:v for k,v in j.items() if k!='proc'} if j else None
            self.send_json(data or {'error':'Not found'},200 if data else 404); return
        m=re.fullmatch(r'/api/files/([a-f0-9]{32})/(original\.wav|cleaned\.wav|restored\.(?:wav|mp3|m4a|flac))',path)
        if m:
            j=JOBS.get(m[1]);
            if j and j['status']=='done':
                file=WORK/m[1]/m[2]; ct={'wav':'audio/wav','mp3':'audio/mpeg','m4a':'audio/mp4','flac':'audio/flac'}[file.suffix[1:]]; self.file(file,ct,'download=1' in u.query); return
        self.send_error(404)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--port',type=int,default=8791); p.add_argument('--no-browser',action='store_true'); args=p.parse_args()
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'): raise SystemExit('Install FFmpeg first (Mac: brew install ffmpeg).')
    try:
        http=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError as exc:
        raise SystemExit(f'Humanizer cannot bind port {args.port}: {exc}. No browser was opened. Choose an unused port with --port; do not use the Instrumental Studio ports 8765 or 8766.')
    url=f'http://127.0.0.1:{args.port}'
    print(f'Auraluna Humanizer — {url}\nLocal audio stays on this computer. Ctrl+C to stop. Temporary files are cleared on normal exit.',flush=True)
    if not args.no_browser: threading.Timer(.3,lambda:webbrowser.open(url)).start()
    try: http.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        with LOCK:
            for j in JOBS.values():
                j['cancel']=True; p=j.get('proc');
                if p and p.poll() is None: p.terminate()
        http.server_close(); shutil.rmtree(WORK,ignore_errors=True)
if __name__=='__main__': main()
