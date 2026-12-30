import json
from pathlib import Path
import tempfile
import subprocess
import unittest
import wave
import numpy as np
from voice_master import write_raw, master, validate_source, SOURCE_RATE
from audio_quality import require_clean, measure, technical, fidelity
from render import prepare_phrase

class CleanVoice(unittest.TestCase):
    def signal(self):
        # A voiced speech-band harmonic test signal with a varying amplitude;
        # not a substitute for listening to the neural voice.
        t=np.arange(SOURCE_RATE*4)/SOURCE_RATE
        signal=(.10*np.sin(2*np.pi*164*t)+.018*np.sin(2*np.pi*492*t)+.008*np.sin(2*np.pi*3000*t))
        return (signal*(.6+.3*np.sin(t*13))).astype(np.float32)

    def test_static_master_and_actual_aac(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);x=self.signal()
            write_raw(p/"raw.wav",x);r=master(p/"raw.wav",p/"voice.wav",expected_samples=len(x)*2)
            with wave.open(str(p/"voice.wav")) as w:
                self.assertEqual((w.getframerate(),w.getnframes()),(48000,2*len(x)))
            self.assertLessEqual(r["output"]["true_peak_dbtp"],-2.5)
            subprocess.run(["ffmpeg","-v","error","-y","-i",str(p/"voice.wav"),"-c:a","aac","-b:a","256k",str(p/"encoded.m4a")],check=True)
            d=measure(p/"encoded.m4a");d.update(technical(p/"encoded.m4a"))
            require_clean(d);self.assertEqual(d["clipped_samples"],0)
            self.assertGreater(fidelity(p/"voice.wav",p/"encoded.m4a")["worst_snr_db"],16)
            # Same duration, altered voice: timing alone would not certify it.
            subprocess.run(["ffmpeg","-v","error","-y","-i",str(p/"voice.wav"),"-af","lowpass=f=180","-c:a","aac",
                str(p/"muffled.m4a")],check=True)
            with self.assertRaisesRegex(ValueError,"degraded"):fidelity(p/"voice.wav",p/"muffled.m4a")

    def test_sparse_peaks_do_not_force_quiet_narration(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);x=self.signal()*.12
            # Sparse, non-clipped transients cause an extreme crest factor.
            for i in range(5000,len(x),20000):
                x[i:i+12]+=.8*np.hanning(12)
            write_raw(p/"raw.wav",x)
            r=master(p/"raw.wav",p/"voice.wav",expected_samples=len(x)*2)
            self.assertTrue(r["peak_limiter"])
            self.assertLess(r["input"]["integrated_lufs"]-2.5-r["input"]["true_peak_dbtp"],-21)
            require_clean(r["output"])
            self.assertLessEqual(r["output"]["true_peak_dbtp"],-2.5)
            with wave.open(str(p/"voice.wav")) as w:self.assertEqual(w.getnframes(),len(x)*2)
            self.assertTrue((p/"voice-master-attempt.json").exists())

    def test_source_clipping_and_master_peak_fail(self):
        with self.assertRaises(ValueError):validate_source(np.ones(SOURCE_RATE))
        with self.assertRaises(ValueError):validate_source(np.zeros(SOURCE_RATE))
        for invalid in (dict(integrated_lufs=-26,true_peak_dbtp=-2,loudness_range_lu=1),
                        dict(integrated_lufs=-16,true_peak_dbtp=.5,loudness_range_lu=1),
                        dict(integrated_lufs=-16,true_peak_dbtp=-2,loudness_range_lu=1,clipped_samples=1)):
            with self.assertRaises(ValueError):require_clean(invalid)

    def test_natural_phrase_join_preserves_word_samples(self):
        x=np.zeros(2*SOURCE_RATE,dtype=np.float32)
        words=[(6000,10000,"one"),(33000,36500,"two")]
        for a,b,_ in words:x[a:b]=.1
        x[19000:23000]=.008  # actual breath must not be cut
        y,m=prepare_phrase(x,words)
        self.assertEqual(m[1][0]-m[0][1],words[1][0]-words[0][1])
        for (a,b,_),(c,d,_) in zip(m,words):np.testing.assert_array_equal(y[a:b],x[c:d])
        self.assertIn(np.float32(.008),y)
        x[19000:23000]=0
        y,m=prepare_phrase(x,words)
        self.assertLess(m[1][0]-m[0][1],.65*SOURCE_RATE)

    def test_narration_only_mix_is_bit_exact(self):
        from soundtrack import mix
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);write_raw(p/"raw.wav",self.signal())
            master(p/"raw.wav",p/"voice.wav",expected_samples=4*48000)
            mix(p,[0.,4.],[])
            self.assertEqual((p/"voice.wav").read_bytes(),(p/"mix.wav").read_bytes())

if __name__=="__main__":unittest.main()


class NarrationPauseTests(unittest.TestCase):
    def test_sentence_join_counts_existing_quiet_inside_word_clock(self):
        for tail in (0, round(.31*SOURCE_RATE)):
            with self.subTest(tail=tail):
                x=np.zeros(2*SOURCE_RATE,dtype=np.float32)
                x[4800:24000]=.1
                words=[(3600,24000+tail,'focus')]
                first,_=prepare_phrase(x,words,first=True)
                second,mapped=prepare_phrase(x,words,previous=first)
                start,end,_=mapped[0]
                np.testing.assert_array_equal(second[start:end],x[3600:24000+tail])
                pause=len(first)-1-np.flatnonzero(first)[-1]+np.flatnonzero(second)[0]
                self.assertGreaterEqual(pause,.32*SOURCE_RATE)
                self.assertLess(pause,.5*SOURCE_RATE)

    def test_preflight_detects_long_pause_and_excludes_closing_card(self):
        from voice_master import check_narration_pauses
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'voice.wav'
            signal=CleanVoice().signal()
            signal[SOURCE_RATE:2*SOURCE_RATE]=0
            write_raw(path,signal)
            check_narration_pauses(path,1)
            with self.assertRaisesRegex(ValueError,'extended quiet section at'):
                check_narration_pauses(path,4)
