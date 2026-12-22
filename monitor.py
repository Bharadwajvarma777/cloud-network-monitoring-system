"""Local, single-operator network monitor; no third-party dependencies."""
import csv
import io
import ipaddress
import json
import platform
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import argparse

ROOT = Path(__file__).resolve().parent

def validate(data):
    name = str(data.get("name", "")).strip()
    if not 1 <= len(name) <= 60 or any(ord(c) < 32 for c in name):
        raise ValueError("Enter a device name (1–60 characters).")
    host = str(ipaddress.ip_address(str(data.get("host", "")).strip()))
    method = data.get("method", "TCP")
    if method not in ("TCP", "ICMP"):
        raise ValueError("Choose TCP or ICMP.")
    port = None
    if method == "TCP":
        try:
            port = int(data.get("port"))
        except (ValueError, TypeError):
            raise ValueError("Enter a valid TCP port.")
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
    return name, host, method, port

def probe(host, method, port, timeout=2):
    """Return status, measured ms (success only), detail."""
    if method == "TCP":
        start = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return "Online", round((time.perf_counter()-start)*1000, 2), "TCP connection established"
        except OSError as e:
            return "Offline", None, type(e).__name__
    ping = shutil.which("ping")
    if not ping:
        return "Unknown", None, "System ping utility unavailable"
    if platform.system() == "Windows":
        args = [ping, "-n", "1", "-w", str(int(timeout*1000)), host]
    else:
        args = [ping, "-c", "1", host]
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout+1)
        match = re.search(r"time\s*([=<])\s*([\d.]+)\s*ms", out.stdout, re.I)
        if out.returncode == 0 and match:
            return "Online", float(match.group(2)), "ICMP reply; <1 ms displayed as 1 ms if reported"
        if out.returncode == 0:
            return "Unknown", None, "Ping output could not confirm latency"
        if "permission" in (out.stderr+out.stdout).lower():
            return "Unknown", None, "ICMP permission denied"
        return "Offline", None, "No successful ICMP reply"
    except subprocess.TimeoutExpired:
        return "Offline", None, "Ping timed out"
    except OSError:
        return "Unknown", None, "Ping could not run"

class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,host TEXT NOT NULL,method TEXT NOT NULL,port INTEGER);
            CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY AUTOINCREMENT,device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,checked_at TEXT NOT NULL,status TEXT NOT NULL,latency REAL,detail TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS checks_device ON checks(device_id,id);
            """)
    def connect(self):
        db=sqlite3.connect(self.path)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db
    def add(self, data):
        values=validate(data)
        with self.connect() as db:
            if db.execute("SELECT COUNT(*) FROM devices").fetchone()[0]>=20:
                raise ValueError("Limit: 20 devices.")
            return db.execute("INSERT INTO devices(name,host,method,port) VALUES(?,?,?,?)",values).lastrowid
    def remove(self, ident):
        with self.connect() as db:
            return db.execute("DELETE FROM devices WHERE id=?",(ident,)).rowcount
    def list(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT d.*, COALESCE(c.status,'Unknown') status,c.latency,c.checked_at,c.detail FROM devices d LEFT JOIN checks c ON c.id=(SELECT MAX(id) FROM checks WHERE device_id=d.id) ORDER BY d.id""")]
    def run(self):
        from concurrent.futures import ThreadPoolExecutor
        devices=self.list()
        def check(d):
            result=probe(d["host"],d["method"],d["port"])
            with self.connect() as db:
                db.execute("""INSERT INTO checks(device_id,checked_at,status,latency,detail) SELECT id,?,?,?,? FROM devices WHERE id=?""",(datetime.now(timezone.utc).isoformat(timespec="seconds"),*result,d["id"]))
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(check,devices))
        return self.list()
    def history(self, limit=100):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT d.name,d.host,d.method,d.port,c.checked_at,c.status,c.latency,c.detail FROM checks c JOIN devices d ON d.id=c.device_id ORDER BY c.id DESC LIMIT ?""",(limit,))]
    def export(self):
        out=io.StringIO()
        fields=["name","host","method","port","checked_at","status","latency","detail"]
        writer=csv.DictWriter(out,fieldnames=fields)
        writer.writeheader()
        for r in self.history(100000):
            # Prevent spreadsheet formula interpretation in user-provided names.
            if r["name"].lstrip().startswith(("=","+","-","@")):
                r["name"]="'"+r["name"]
            writer.writerow(r)
        return out.getvalue()

def make_server(path, port=8000, seed=True):
    store=Store(path)
    token=secrets.token_urlsafe(24)
    import threading
    lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def send(self, code, data, mime="application/json", attachment=False):
            if mime=="application/json":
                data=json.dumps(data).encode()
            elif isinstance(data,str):
                data=data.encode()
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            if attachment: self.send_header("Content-Disposition",'attachment; filename="network-report.csv"')
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            p=urlsplit(self.path).path
            if p=="/api/state":
                self.send(200,{"devices":store.list(),"history":store.history(),"token":token})
            elif p=="/api/report":
                self.send(200,store.export(),"text/csv; charset=utf-8",True)
            elif p in ("/","/style.css","/app.js"):
                file={"/":"index.html","/style.css":"style.css","/app.js":"app.js"}[p]
                mime={"/":"text/html","/style.css":"text/css","/app.js":"application/javascript"}[p]
                self.send(200,(ROOT/"static"/file).read_bytes(),mime+"; charset=utf-8")
            else: self.send(404,{"error":"Not found"})
        def do_POST(self):
            if self.headers.get("X-Monitor-Token")!=token:
                return self.send(403,{"error":"Invalid request token; refresh the page."})
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<=size<=8192: raise ValueError("Request too large.")
                data=json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(data,dict): raise ValueError("Expected an object.")
                p=urlsplit(self.path).path
                if p=="/api/devices":
                    return self.send(201,{"id":store.add(data)})
                if p=="/api/remove":
                    return self.send(200,{"removed":store.remove(int(data["id"]))})
                if p=="/api/check":
                    if not lock.acquire(False): return self.send(409,{"error":"A check is already running."})
                    try: return self.send(200,{"devices":store.run()})
                    finally: lock.release()
                self.send(404,{"error":"Not found"})
            except (ValueError, TypeError, KeyError) as e:
                self.send(400,{"error":str(e)})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.store=store
    if seed and not store.list():
        store.add({"name":"Local dashboard","host":"127.0.0.1","method":"TCP","port":server.server_port})
        store.add({"name":"Local standby service","host":"127.0.0.1","method":"TCP","port":65530})
    return server

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--db",default=str(ROOT/"monitor.db"))
    args=parser.parse_args()
    server=make_server(args.db,args.port)
    print(f"Open http://127.0.0.1:{server.server_port} (Ctrl+C to stop)",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
