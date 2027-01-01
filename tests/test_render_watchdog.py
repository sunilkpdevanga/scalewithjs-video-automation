import unittest
from unittest import mock
from scalewithtech import render
class T(unittest.TestCase):
 def test_workers_cpu(self):
  with mock.patch.dict('os.environ',{},clear=True):
   import os; self.assertEqual(render.render_workers(),min(8,os.cpu_count() or 4))
 def test_watchdog_kills_hung_ffmpeg(self):
  # ffmpeg reading raw frames then sleeping via lavfi? Use cat-like hang: python -c sleep, frames generator yields one frame
  from PIL import Image
  frames=[Image.new('RGB',(16,16))]
  with self.assertRaises(Exception):
   render._pipe_frames(['python3','-c','import time;time.sleep(30)'],frames,'test',timeout=1)
 def test_retry_failed_chunk(self):
  calls={'n':0}
  def flaky(job):
   calls['n']+=1
   if calls['n']==1: raise RuntimeError('watchdog timeout')
   return job['segment']
  with mock.patch.object(render,'_render_chunk',flaky), mock.patch.dict('os.environ',{'SWT_RENDER_POOL':'thread'}):
   render._run_chunk_jobs([{'segment':'x.mp4'}],'Test')
  self.assertEqual(calls['n'],2)
if __name__=='__main__': unittest.main()
