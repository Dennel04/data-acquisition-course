import json
import csv
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'notebooks')]
import pressure_analysis as pa
import comparator_model as cm
import drop_logger as dl


class Pressure(unittest.TestCase):
    def test_actual_dt(self):
        t=np.array([0,.01,.03,.06,.07,.09]);p=3*t
        _,d=pa.signals(t,p);np.testing.assert_allclose(d['raw'][1:],3)
    def test_reject_time(self):
        with self.assertRaises(ValueError):pa.signals([0,1,2,2,4,5],[0]*6)
    def test_causal(self):
        x=np.zeros(15);x[8:]=10;t=np.arange(15)*.01
        a,d=pa.signals(t,x);self.assertEqual(a['mean5'][7],0);self.assertEqual(a['mean5'][8],2);self.assertEqual(a['median5'][9],0);self.assertEqual(a['median5'][10],10)
        self.assertTrue(np.isnan(d['mean5'][4]))
    def test_noise_delay(self):
        t=np.arange(1001)/100;p=np.maximum(0,np.minimum(100,(t-3)*200))+np.sin(2*np.pi*30*t)
        _,_,_,m,_=pa.analyze_one(t,p);self.assertLess(m['mean5']['base_std_kpa_s'],m['raw']['base_std_kpa_s']);self.assertAlmostEqual(m['mean5']['delay_ms'],20,delta=10)
    def test_spectrum(self):
        t=np.arange(200)/100; f,s=pa.periodogram(np.sin(2*np.pi*12*t),100);self.assertEqual(f[np.argmax(s)],12)


class Comparator(unittest.TestCase):
    def test_thresholds(self):
        a,b=cm.thresholds();self.assertAlmostEqual(a,1.5);self.assertAlmostEqual(b,1.818181818)
    def test_hysteresis(self):
        self.assertEqual(cm.simulate([1.2,1.7,2.2,1.7,1.55,1.3]),[False,False,True,True,True,False])
    def test_noise(self): self.assertFalse(any(cm.simulate([1.2]+[1.55,1.73]*20)))
    def test_nonfinite_voltage(self):
        with self.assertRaises(ValueError):
            cm.simulate([1.2, float('nan')])
        with self.assertRaises(ValueError):
            cm.thresholds(rfeedback=float('inf'))


class Logger(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)
        im=Image.new('RGB',(100,100),'white');ImageDraw.Draw(im).rectangle((40,40,59,59),fill='black');im.save(self.path/'image.png');Image.new('RGB',(100,100),'white').save(self.path/'scale.png')
        common=dict(boot_id='boot01',operation_id=1)
        self.stream=[dict(common,event='sample',t_ms=0,seq=0,adc=1000,missed=0,config='opamp'),dict(common,event='dispense_start',t_ms=10,pulse_ms=20),dict(common,event='sample',t_ms=10,seq=1,adc=1100,missed=0,config='opamp'),dict(common,event='sample',t_ms=20,seq=2,adc=1200,missed=0,config='opamp'),dict(common,event='dispense_end',t_ms=30),dict(common,event='sample',t_ms=30,seq=3,adc=1300,missed=0,config='opamp')]
        self.m=dict(common,source_kind='synthetic',drop_id='drop_test',pulse_ms=20,plate_id='p1',grid=[1,1],nozzle='n1',stream_file='stream.jsonl',image_file='image.png',scale_image_file='scale.png',scale_session_confirmed=True,calibration={'points_px':[[0,0],[50,0]],'distance_mm':10,'distance_uncertainty_mm':.1},roi=[20,20,80,80],threshold=100,layer_height_mm=.6,placement={'model_id':'m1','screen_center_px':[49.5,49.5]})
        self.save()
    def tearDown(self):self.tmp.cleanup()
    def save(self):
        (self.path/'stream.jsonl').write_text('\n'.join(map(json.dumps,self.stream))+'\n');(self.path/'manifest.json').write_text(json.dumps(self.m))
    def run_import(self):return dl.import_drop(self.path/'manifest.json',self.path/'out')
    def test_area_and_volume(self):
        x,overlay=dl.image_measure(self.path/'image.png',self.path/'scale.png',self.m['calibration'],self.m['roi'],100,.6)
        self.assertEqual(x['area_px'],400);self.assertAlmostEqual(x['area_mm2'],16);self.assertAlmostEqual(x['volume_ul'],9.6);self.assertGreater(x['measurement_uncertainty_pct'],0)
    def test_import_preserves_bytes_and_exports(self):
        out=self.run_import();meta=json.loads((out/'metadata.json').read_text());self.assertEqual(meta['source_kind'],'synthetic');self.assertTrue(meta['review_required']);self.assertEqual(meta['rate_hz'],100);self.assertEqual((out/'stream_file_drop_test.jsonl').read_bytes(),(self.path/'stream.jsonl').read_bytes());self.assertEqual((out/'image_file_drop_test.png').read_bytes(),(self.path/'image.png').read_bytes());self.assertTrue((out/'drops_candidate.csv').exists());self.assertTrue((out/'placement_candidate.csv').exists())
    def test_duplicate_id(self):
        self.run_import();
        with self.assertRaises(FileExistsError):self.run_import()
    def test_duplicate_operation(self):
        self.run_import();self.m['drop_id']='drop_other';self.save()
        with self.assertRaises(ValueError):self.run_import()
    def test_missing_sample(self):
        self.stream[3]['seq']=5;self.save()
        with self.assertRaises(ValueError):self.run_import()
    def test_wrong_session(self):
        self.stream[3]['boot_id']='wrong';self.save()
        with self.assertRaises(ValueError):self.run_import()
    def test_missing_end(self):
        self.stream.pop(4);self.save()
        with self.assertRaises(ValueError):self.run_import()
    def test_missing_image(self):
        (self.path/'image.png').unlink()
        with self.assertRaises(ValueError):self.run_import()
    def test_missing_calibration(self):
        self.m['scale_session_confirmed']=False;self.save()
        with self.assertRaises(ValueError):self.run_import()
    def test_string_is_not_calibration_confirmation(self):
        self.m['scale_session_confirmed'] = 'false'
        self.save()
        with self.assertRaises(ValueError):
            self.run_import()
    def test_review_package_replays_on_its_own(self):
        out = self.run_import()
        replay = dl.import_drop(out / 'replay_manifest.json', self.path / 'replay')
        for name in ('drops_candidate.csv', 'placement_candidate.csv'):
            self.assertEqual((out / name).read_bytes(), (replay / name).read_bytes())
        for candidate, official in (('drops_candidate.csv', 'drops.csv'),
                                    ('placement_candidate.csv', 'placement.csv')):
            with (out / candidate).open(newline='') as result, (ROOT / 'data' / official).open(newline='') as template:
                self.assertEqual(next(csv.reader(result)), next(csv.reader(template)))
    def test_roi_boundary(self):
        self.m['roi']=[40,40,80,80];self.save()
        with self.assertRaises(ValueError):self.run_import()

    def test_curve_only_without_photo_preserves_alarm_and_uint64(self):
        op = 2**64 - 1
        for row in self.stream:
            row['operation_id'] = str(op)
        self.stream[4].update(event='alarm', why='clog')
        self.m = dict(source_kind='synthetic', boot_id='boot01', operation_id=op,
                      drop_id='drop_test', pulse_ms=20, stream_file='stream.jsonl')
        self.save()
        out = dl.import_drop(self.path / 'manifest.json', self.path / 'out', curve_only=True)
        meta = json.loads((out / 'metadata.json').read_text())
        self.assertEqual((meta['operation_id'], meta['alarm_reason'], meta['alarm_ms']),
                         (str(op), 'clog', 30))
        self.assertIsNone(meta['event_end_ms'])
        self.assertFalse((out / 'drops_candidate.csv').exists())
        self.assertEqual((out / 'stream_file_drop_test.jsonl').read_bytes(),
                         (self.path / 'stream.jsonl').read_bytes())
        with self.assertRaises(ValueError):
            dl.validate_stream(self.path / 'stream.jsonl', 'boot01', op, 20)
        for invalid in (str(2**64), '01', True, 0, 1.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                dl.operation_id(invalid)

    def test_imported_curve_uses_calibration_and_actual_time(self):
        t_ms = [i * 10 + i % 2 for i in range(20)]
        common = dict(boot_id='boot01', operation_id=1, missed=0, config='opamp')
        self.stream = [dict(common, event='sample', t_ms=t, seq=i, adc=1000 + t)
                       for i, t in enumerate(t_ms)]
        self.stream.insert(1, dict(common, event='dispense_start', t_ms=1, pulse_ms=20))
        self.stream.insert(4, dict(common, event='dispense_end', t_ms=21))
        self.save()
        out = dl.import_drop(self.path / 'manifest.json', self.path / 'out', curve_only=True)
        curve = out / 'curve_drop_test.csv'
        calibration = self.path / 'calibration.json'
        entry = dict(config='opamp', source='synthetic', pa_per_code=20, offset_pa=-20000,
                     adc_range=[900, 1300])
        calibration.write_text(json.dumps(dict(entry, config='raw')))
        with self.assertRaises(ValueError):
            pa.analyze_curve(curve, calibration, self.path / 'analysis')
        calibration.write_text(json.dumps(entry))
        result = self.path / 'analysis'
        pa.analyze_curve(curve, calibration, result, window_ms=(50, 190))
        summary = json.loads((result / 'summary.json').read_text())
        self.assertTrue(summary['spectrum_interpolated'])
        self.assertEqual(summary['spectrum_rate_hz'], 100)
        self.assertAlmostEqual(summary['metrics']['raw']['derivative_std_kpa_s'], 0, places=10)
        with (result / 'signals.csv').open(newline='') as handle:
            samples = list(csv.DictReader(handle))
        self.assertAlmostEqual(float(samples[-1]['raw_derivative_kpa_s']), 20)
        self.assertEqual(samples[1]['mean5_pressure_kpa'], '')

if __name__=='__main__':unittest.main()
