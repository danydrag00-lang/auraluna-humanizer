import pathlib,tempfile,unittest,subprocess
import numpy as np
import vibration_removal as v

RATE=16000
def fixture(hum=False,vibrato=False):
    analyzer=v.Analyzer(RATE);t=np.arange(RATE)/RATE
    for i in range(24):
        f=[220,277,330,392][(i//2)%4]
        amp=.055 if i%4<2 else .13
        phase=2*np.pi*f*t+(0.9*np.sin(2*np.pi*5*t) if vibrato else 0)
        x=amp*np.sin(phase)+amp*.25*np.sin(2*phase)
        if hum:x=x+.009*np.sin(2*np.pi*50*t)+.006*np.sin(2*np.pi*100*t)
        x=x[:,None];power=np.abs(np.fft.rfft(x*np.hanning(RATE)[:,None],axis=0))**2
        analyzer.add(x,power,i)
    return analyzer.finish()
class VibrationTests(unittest.TestCase):
    def test_clean_and_vibrato_not_auto_filtered(self):
        for natural in (False,True):
            report,_=fixture(vibrato=natural)
            with tempfile.TemporaryDirectory() as d:
                f,r=v.build(report,RATE,v.settings({'enabled':True}),pathlib.Path(d)/'commands.txt',True)
                self.assertEqual(f,[]);self.assertFalse(r['applied'])
    def test_hum_family_and_filter(self):
        report,_=fixture(hum=True)
        with tempfile.TemporaryDirectory() as d:
            f,r=v.build(report,RATE,v.settings({'enabled':True,'overall':100,'hum':100,'low':100,'preserve':90}),pathlib.Path(d)/'commands.txt',True)
            self.assertTrue(r['applied'],report)
            self.assertTrue({50,100}.issubset({c['frequency_hz'] for c in r['corrections']}))
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=50:sample_rate=16000:duration=24','-af',','.join(f),'-f','null','-'],check=True)
    def test_verification_rollback(self):
        a=np.zeros(8001);a[50]=.01;a[220]=.5;a[330]=.3
        b=a.copy();b[50]*=.5
        c=[{'frequency_hz':50,'width_hz':2.5}]
        self.assertEqual(v.verify(a,b,c)[0],[])
        self.assertTrue(v.verify(a,a,c)[0])
        b[220]*=.01
        self.assertTrue(v.verify(a,b,c)[0])
if __name__=='__main__':unittest.main()
