"""Synthetic automation and filter graph tests; not acoustic listening tests."""
import pathlib,tempfile,subprocess,unittest
import numpy as np
import tone_smoothing as t

class ToneTests(unittest.TestCase):
    def test_clean_auto_no_filter(self):
        rows=[[-25,-55,-20,-20,-4,-45,-50,-70]]*20
        with tempfile.TemporaryDirectory() as d:
            f,r=t.build(rows,44100,t.settings({'enabled':True}),pathlib.Path(d)/'commands.txt',True)
            self.assertEqual(f,[]);self.assertFalse(r['applied'])
    def test_outlier_and_command_execution(self):
        rows=[[-25,-55,-20,-20,-4,-45,-50,-70]]*10+[[-15,-55,-20,-20,-4,-8,-9,-15]]*8
        with tempfile.TemporaryDirectory() as d:
            f,r=t.build(rows,44100,t.settings({'enabled':True,'preset':'sleep'}),pathlib.Path(d)/'commands.txt',True)
            self.assertTrue(r['applied']);self.assertLessEqual(max(r['max_change_db']),3)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=3200:sample_rate=44100:duration=18','-af',','.join(f),'-f','null','-'],check=True)
    def test_manual_and_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            f,r=t.build([[-25,-55,-20,-20,-4,-45,-50,-70]]*10,44100,t.settings({'enabled':True,'bands':[0,0,0,0,-99,0,99]}),pathlib.Path(d)/'commands.txt')
            self.assertTrue(r['applied']);self.assertLessEqual(max(r['max_change_db']),6)
    def test_rollback_check(self):
        a={'tone_profile':{'band_median_db':[-20]*7,'rms_p20_db':-30,'rms_p80_db':-20}}
        b={'tone_profile':{'band_median_db':[-20]*6+[-30],'rms_p20_db':-22,'rms_p80_db':-20}}
        self.assertEqual(len(t.fidelity(a,b)),2)
if __name__=='__main__':unittest.main()
