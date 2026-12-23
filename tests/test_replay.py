"""No payloads sent. Verify release transport gates independent of external providers."""
import os,tempfile,unittest
from unittest.mock import patch
from xiaojing_memory import ENGINE
from run import Go,signature
import go_backend as go
class ReleaseGuards(unittest.TestCase):
    def setUp(self):
        self.req={"model":go.MODEL,"questions":{"p":{"type":"noul"}}}
    def test_replay_with_online_environment_does_not_send(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"XJ_GO_ONLINE":"1","BAILIAN_GO":"1"}),patch.object(go,"post",side_effect=AssertionError("network")):
            with self.assertRaisesRegex(ValueError,"offline cache"):
                Go(d,1,False)(signature(self.req),self.req)
    def test_budget_before_dispatch(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"XJ_GO_ONLINE":"1","BAILIAN_GO":"1"}),patch.object(go,"post",side_effect=AssertionError("network")):
            g=Go(d,1,True);g.count=1
            with self.assertRaisesRegex(ValueError,"budget exhausted"):
                g(signature(self.req),self.req)
    def test_local_no_pivot_is_explicit(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"XJ_GO_ONLINE":"","BAILIAN_GO":"","XJ_ALLOW_HISTORICAL_FALLBACK":""}):
            with self.assertRaisesRegex(ValueError,"fallback"):
                Go(d,1,True)(signature(self.req),self.req)
