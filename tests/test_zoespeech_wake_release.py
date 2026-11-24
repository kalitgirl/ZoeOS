import importlib.util
import os
import threading
import unittest
from unittest.mock import patch
from zoeos_integration import zoespeech_keyword as kw


class WakeReleaseTests(unittest.TestCase):
    def test_unknown_backend_never_falls_back(self):
        with patch.dict(os.environ,{"ZOEOS_WAKE_BACKEND":"typo"},clear=True):
            config=kw.configuration()
            self.assertTrue(config["requested"])
            self.assertFalse(config["configured"])
            with self.assertRaisesRegex(kw.WakeError,"wake_not_configured"):
                kw.start()

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"numpy optional")
    def test_cancel_while_inference_running(self):
        entered,release,cancelled=threading.Event(),threading.Event(),threading.Event()
        outcomes=[]
        class SlowModel:
            def predict(self,frame):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test timeout")
                return {"hey_zoe":.99}
        config={"requested":True,"configured":True,"backend":"openwakeword","threshold":.65}
        with patch.object(kw,"configuration",return_value=config),patch.object(kw,"_model",return_value=SlowModel()):
            sid=kw.start()["session_id"]
            with kw._LOCK:
                kw._ACTIVE["gate"].frames=12
                kw._ACTIVE["gate"].streak=1
            def append():
                try:
                    outcomes.append(kw.append(sid,0,b"\0"*2560))
                except kw.WakeError as exc:
                    outcomes.append(str(exc))
            def cancel():
                try:
                    kw.cancel(sid)
                finally:
                    cancelled.set()
            worker=threading.Thread(target=append,daemon=True)
            killer=threading.Thread(target=cancel,daemon=True)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                killer.start()
                self.assertTrue(cancelled.wait(1),"cancel blocked by inference")
                with self.assertRaisesRegex(kw.WakeError,"wake_busy"):
                    kw.start()
            finally:
                release.set()
                worker.join(5)
                if killer.ident is not None:
                    killer.join(5)
                with kw._LOCK:
                    kw._clear()
            self.assertFalse(worker.is_alive())
            self.assertEqual(outcomes,["wake_session_not_found"])
            self.assertFalse(kw._INFERENCE.locked())
            fresh=kw.start()["session_id"]
            self.assertNotEqual(fresh,sid)
            kw.cancel(fresh)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"numpy optional")
    def test_expired_session_cannot_publish_wake(self):
        class Model:
            def predict(self,frame):
                with kw._LOCK:
                    kw._ACTIVE["expires"]=0
                return {"hey_zoe":.99}
        config={"requested":True,"configured":True,"backend":"openwakeword","threshold":.65}
        with patch.object(kw,"configuration",return_value=config),patch.object(kw,"_model",return_value=Model()):
            sid=kw.start()["session_id"]
            try:
                with kw._LOCK:
                    kw._ACTIVE["gate"].frames=12
                    kw._ACTIVE["gate"].streak=1
                with self.assertRaisesRegex(kw.WakeError,"wake_session_not_found"):
                    kw.append(sid,0,b"\0"*2560)
                self.assertIsNone(kw._ACTIVE)
                self.assertFalse(kw._INFERENCE.locked())
            finally:
                with kw._LOCK:
                    kw._clear()


if __name__=="__main__":
    unittest.main()
