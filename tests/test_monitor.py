import unittest, tempfile, threading, socket, json, urllib.request, urllib.error
from pathlib import Path
from monitor import Store, validate, probe, make_server

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"test.db")
    def tearDown(self): self.tmp.cleanup()
    def test_valid_ipv4(self): self.assertEqual(validate({"name":"Router","host":"127.0.0.1","method":"TCP","port":443}),("Router","127.0.0.1","TCP",443))
    def test_invalid_ip(self):
        with self.assertRaises(ValueError): validate({"name":"x","host":"bad; command","method":"ICMP"})
    def test_invalid_port(self):
        with self.assertRaises(ValueError): validate({"name":"x","host":"127.0.0.1","port":65536})
    def test_tcp_open_and_closed(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1];s.listen()
            status,ms,_=probe("127.0.0.1","TCP",port)
            self.assertEqual(status,"Online");self.assertGreaterEqual(ms,0)
        self.assertEqual(probe("127.0.0.1","TCP",port)[0],"Offline")
    def test_persistence_and_delete(self):
        k=self.store.add({"name":"x","host":"127.0.0.1","port":1})
        self.assertEqual(Store(self.store.path).list()[0]["status"],"Unknown")
        self.store.run();self.assertEqual(len(self.store.history()),1)
        self.store.remove(k);self.assertEqual(self.store.history(),[])
    def test_csv_header_and_formula(self):
        self.store.add({"name":"=1+1","host":"127.0.0.1","port":1}); self.store.run()
        self.assertIn("name,host,method,port,checked_at,status,latency,detail",self.store.export())
        self.assertIn("'=1+1",self.store.export())
    def test_icmp_unavailable(self):
        from unittest.mock import patch
        with patch("monitor.shutil.which",return_value=None):
            self.assertEqual(probe("127.0.0.1","ICMP",None)[0],"Unknown")
    def test_api(self):
        server=make_server(Path(self.tmp.name)/"api.db",0,seed=False)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        url=f"http://127.0.0.1:{server.server_port}"
        try:
            def get(p): return urllib.request.urlopen(url+p).read()
            token=json.loads(get("/api/state"))["token"]
            def post(p,d,key=token):
                return urllib.request.urlopen(urllib.request.Request(url+p,data=json.dumps(d).encode(),headers={"X-Monitor-Token":key,"Content-Type":"application/json"}))
            with self.assertRaises(urllib.error.HTTPError) as cm: post("/api/check",{},"bad")
            self.assertEqual(cm.exception.code,403)
            post("/api/devices",{"name":"Dashboard","host":"127.0.0.1","port":server.server_port}).close()
            post("/api/check",{}).close()
            state=json.loads(get("/api/state"))
            self.assertEqual(state["devices"][0]["status"],"Online")
            self.assertIn(b"Dashboard",get("/api/report"))
            post("/api/remove",{"id":state["devices"][0]["id"]}).close()
            self.assertEqual(json.loads(get("/api/state"))["devices"],[])
            self.assertIn(b"Network overview",get("/"))
        finally: server.shutdown();server.server_close();t.join()
if __name__=="__main__": unittest.main()
