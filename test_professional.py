"""Reproducible synthetic integration benchmarks; not acoustic listening tests.
Run python test_professional.py (8 seconds), or python test_professional.py --hour.
The hour test creates temporary files; allow several GB of disk space.
"""
import argparse, json, pathlib, subprocess, tempfile, time
import server as s
import professional as p

def run(seconds):
    with tempfile.TemporaryDirectory(prefix='auraluna-benchmark-') as d:
        folder=pathlib.Path(d); source=folder/'source.wav'; out=folder/'exports'; out.mkdir()
        # Known signal: tonal material plus controlled subsonic contamination for the short fixture.
        if seconds==8:
            signal='0.12*sin(2*PI*220*t)+0.04*sin(2*PI*440*t)+0.055*sin(2*PI*8*t)|0.11*sin(2*PI*220*t)+0.035*sin(2*PI*440*t)+0.05*sin(2*PI*8*t)'
        else:
            signal='0.12*sin(2*PI*220*t)*(0.7+0.3*sin(2*PI*0.2*t))+0.04*sin(2*PI*440*t)|0.11*sin(2*PI*220*t)*(0.7+0.3*sin(2*PI*0.2*t))+0.035*sin(2*PI*440*t)'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'aevalsrc={signal}:s=48000:d={seconds}','-c:a','pcm_s16le',str(source)],check=True)
        job={'cancel':False}; started=time.monotonic()
        r=p.render_auto(job,{'path':source,'info':s.probe(source)},out,s.ff,s.measure,s.probe,s.update,s.gain_for,s.LOCK)
        assert abs(r['duration']-seconds)<.01
        assert r['files']==['restored.wav','restored.m4a']
        assert r['export']['peak']<=-1.99 and r['m4a']['peak']<=-1.99
        if seconds==8:
            assert r['attempts'][0]['filters']
            assert r['wav_analysis']['sub20_fraction'] < r['analysis']['sub20_fraction']*.2
        else:
            assert not r['attempts'][0]['filters'], 'Clean fixture should not receive speculative EQ'
        report={k:r[k] for k in ('duration','rate','channels','original','export','m4a','attempts','qa')}
        report.update(source_sub20=r['analysis']['sub20_fraction'],wav_sub20=r['wav_analysis']['sub20_fraction'],decoded_m4a_duration=r['m4a_analysis']['duration'],wav_bytes=(out/'restored.wav').stat().st_size,m4a_bytes=(out/'restored.m4a').stat().st_size,elapsed_seconds=round(time.monotonic()-started,2))
        print(json.dumps(report,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--hour',action='store_true'); args=parser.parse_args()
    try: run(3600 if args.hour else 8)
    finally: s.shutil.rmtree(s.WORK,ignore_errors=True)
