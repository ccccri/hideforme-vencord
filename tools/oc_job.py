#!/usr/bin/env python3
"""Run OpenCode jobs under supervision, and watch them in a browser.

An agent that starts `opencode run` in the background and then just waits cannot tell a slow model from a dead one. This tool
starts the job in its own process group, records its state in a small JSON file, and kills it when it exceeds a total time limit
or prints nothing for too long. A web page on localhost shows every job, live.

    oc_job.py smoke [--model M]                     # 1 short question; proves the model answers (exit 0 = works)
    oc_job.py run --model M [--timeout S] [--stall S] [--cwd DIR] [--wait] "prompt"
    oc_job.py list | status ID | tail ID | kill ID
    oc_job.py web [--port 8765] [--open]            # dashboard, http://127.0.0.1:8765 (this machine only)

States: starting, running, done (exit 0), failed (exit not 0), timeout, stalled, killed. Jobs live in ~/.cache/oc-jobs/<id>/
(job.json, out.log). Standard library only.
"""
import argparse
import html
import http.server
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time

BASE = os.path.expanduser(os.environ.get("OC_JOBS_DIR", "~/.cache/oc-jobs"))
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
DEFAULT_MODEL = "opencode/big-pickle"
FINAL = ("done", "failed", "timeout", "stalled", "killed")


def jdir(job_id):
    return os.path.join(BASE, job_id)


def load(job_id):
    try:
        with open(os.path.join(jdir(job_id), "job.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(job):
    path = os.path.join(jdir(job["id"]), "job.json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(job, f)
    os.replace(tmp, path)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                    # a zombie is not alive
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def kill_group(pgid):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return
        time.sleep(2)


def tail_text(job_id, n=40):
    try:
        with open(os.path.join(jdir(job_id), "out.log"), errors="replace") as f:
            lines = ANSI.sub("", f.read()).splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


def refresh(job):
    """The supervisor may have died with its terminal: a job that says running but whose supervisor is gone is marked."""
    if job["state"] in FINAL or job["state"] == "starting":
        return job
    if not alive(job["supervisor"]):
        job["state"] = "killed"
        job["note"] = "the supervisor disappeared (session closed or machine restarted)"
        job["ended"] = time.time()
        save(job)
    return job


def all_jobs():
    out = []
    try:
        names = sorted(os.listdir(BASE), reverse=True)
    except OSError:
        return out
    for n in names:
        job = load(n)
        if job:
            out.append(refresh(job))
    return out


def supervise(job_id, cmd, cwd, timeout, stall):
    """Runs in the background process: starts the command, watches it, writes the state."""
    job = load(job_id)
    log = os.path.join(jdir(job_id), "out.log")
    with open(log, "wb") as out:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    job.update(state="running", pid=proc.pid, supervisor=os.getpid(), last_output=time.time())
    save(job)
    size, started = -1, time.time()
    while True:
        try:
            rc = proc.wait(timeout=5)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.time()
        cur = job_size(log)
        if cur != size:
            size, job["last_output"] = cur, now
        job["bytes"] = cur
        stop = None
        if load(job_id).get("kill_requested"):
            stop = ("killed", "stopped by the owner")
        elif now - started > timeout:
            stop = ("timeout", f"exceeded {timeout}s in total")
        elif now - job["last_output"] > stall:
            stop = ("stalled", f"no output for {stall}s")
        if stop:
            kill_group(proc.pid)
            proc.wait()
            job.update(state=stop[0], note=stop[1], ended=time.time())
            save(job)
            return
        save(job)
    job.update(state="done" if rc == 0 else "failed", exit=rc, ended=time.time(), bytes=job_size(log))
    save(job)


def job_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def start(prompt, model, timeout, stall, cwd, wait):
    os.makedirs(BASE, exist_ok=True)
    job_id = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
    os.makedirs(jdir(job_id))
    job = dict(id=job_id, model=model, prompt=prompt[:300], cwd=cwd, state="starting", started=time.time(), timeout=timeout,
               stall=stall, supervisor=0, pid=0, last_output=time.time(), bytes=0)
    save(job)
    cmd = ["opencode", "run", "--model", model, prompt]
    if wait:
        supervise(job_id, cmd, cwd, timeout, stall)
    else:
        pid = os.fork()
        if pid == 0:                        # the supervisor: its own session, so a closed terminal does not stop it
            os.setsid()
            if os.fork():
                os._exit(0)
            devnull = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(devnull, fd)
            try:
                supervise(job_id, cmd, cwd, timeout, stall)
            finally:
                os._exit(0)
        os.waitpid(pid, 0)
        for _ in range(50):                 # wait until the supervisor has written its pid
            if load(job_id)["state"] != "starting":
                break
            time.sleep(0.1)
    return job_id


def wait_final(job_id, limit):
    end = time.time() + limit
    while time.time() < end:
        job = refresh(load(job_id))
        if job["state"] in FINAL:
            return job
        time.sleep(1)
    return load(job_id)


def cmd_smoke(args):
    token = "OK-" + secrets.token_hex(3)
    job_id = start(f"Reply with exactly this text and nothing else, do not use any tool: {token}", args.model, 150, 90, os.getcwd(), False)
    job = wait_final(job_id, 170)
    text = tail_text(job_id, 200)
    good = job["state"] == "done" and token in text
    print(f"{'WORKS' if good else 'BROKEN'}: model {args.model}, job {job_id}, state {job['state']}, {int(job.get('ended', time.time()) - job['started'])}s")
    if not good:
        print(text[-800:])
    return 0 if good else 1


def cmd_run(args):
    job_id = start(args.prompt, args.model, args.timeout, args.stall, os.path.abspath(args.cwd), args.wait)
    print(job_id)
    if args.wait:
        job = load(job_id)
        return 0 if job["state"] == "done" else 1
    return 0


def describe(job):
    end = job.get("ended") or time.time()
    return f"{job['id']}  {job['state']:<8} {int(end - job['started']):>5}s  {job['model']}  {job['prompt'][:60]!r}"


def request_kill(job_id):
    job = load(job_id)
    if job and job["state"] not in FINAL:
        job["kill_requested"] = True
        save(job)
        return True
    return False


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenCode jobs</title>
<style>
:root{--bg:#fff;--fg:#1c1c1c;--mut:#666;--card:#f4f4f6;--ok:#1a7f37;--bad:#c62828;--run:#0b63c5;--warn:#9a6700}
@media (prefers-color-scheme:dark){:root{--bg:#16171a;--fg:#e8e8ea;--mut:#9a9aa2;--card:#222428;--ok:#4cc26a;--bad:#ff6b6b;--run:#5aa9ff;--warn:#e3b341}}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:15px/1.4 system-ui,sans-serif;max-width:900px;margin-inline:auto}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--mut);margin-bottom:16px}
.job{background:var(--card);border-radius:10px;padding:12px 14px;margin-bottom:12px}
.top{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.badge{font-weight:600;padding:2px 10px;border-radius:99px;border:1.5px solid currentColor}
.done{color:var(--ok)}.failed,.timeout,.stalled,.killed{color:var(--bad)}.running,.starting{color:var(--run)}
.meta{color:var(--mut);font-size:13px}.prompt{margin:6px 0;white-space:pre-wrap}
pre{background:var(--bg);padding:8px;border-radius:6px;overflow:auto;max-height:220px;font-size:12px;margin:8px 0 0}
button{font:inherit;padding:6px 14px;border-radius:8px;border:1.5px solid var(--bad);background:none;color:var(--bad);cursor:pointer;min-height:36px}
</style></head><body><h1>OpenCode jobs</h1><div class="sub" id="sub"></div><div id="jobs">loading...</div>
<script>
async function tick(){
  try{
    const r=await fetch('jobs');const d=await r.json();
    document.getElementById('sub').textContent='updated '+new Date().toLocaleTimeString()+' - refreshes every 3 s';
    document.getElementById('jobs').innerHTML=d.length?d.map(j=>`<div class="job"><div class="top"><span class="badge ${j.state}">${j.state}</span>
      <b>${j.model}</b><span class="meta">${j.id} - ${j.secs}s - ${j.bytes} bytes${j.silent>20&&j.state=='running'?' - silent for '+j.silent+'s (stall limit '+j.stall+'s)':''}</span>
      ${j.state=='running'||j.state=='starting'?`<button onclick="kill('${j.id}')">Stop</button>`:''}</div>
      <div class="prompt">${j.prompt}</div>${j.note?`<div class="meta">${j.note}</div>`:''}<pre>${j.tail}</pre></div>`).join(''):'no jobs yet';
  }catch(e){document.getElementById('sub').textContent='cannot reach the tool: '+e}
}
async function kill(id){await fetch('kill?id='+id,{method:'POST'});tick()}
tick();setInterval(tick,3000);
</script></body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.split("?")[0] == "/jobs":
            rows = []
            for j in all_jobs()[:30]:
                end = j.get("ended") or time.time()
                rows.append(dict(id=j["id"], model=j["model"], state=j["state"], secs=int(end - j["started"]), bytes=j.get("bytes", 0),
                                 silent=int(time.time() - j.get("last_output", time.time())), stall=j["stall"], note=html.escape(j.get("note", "")),
                                 prompt=html.escape(j["prompt"]), tail=html.escape(tail_text(j["id"], 25))))
            self.send(200, json.dumps(rows), "application/json")
        elif self.path.split("?")[0] in ("/", "/index.html"):
            self.send(200, PAGE, "text/html; charset=utf-8")
        else:
            self.send(404, "not found", "text/plain")

    def do_POST(self):
        m = re.match(r"/kill\?id=([0-9a-f-]+)$", self.path)
        if m and self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost"):
            self.send(200, "ok" if request_kill(m.group(1)) else "no such running job", "text/plain")
        else:
            self.send(400, "bad request", "text/plain")


def cmd_web(args):
    os.makedirs(BASE, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print("dashboard:", url, flush=True)
    if args.open:
        threading.Timer(0.5, lambda: subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("smoke"); p.add_argument("--model", default=DEFAULT_MODEL); p.set_defaults(fn=cmd_smoke)
    p = sub.add_parser("run"); p.add_argument("prompt"); p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--timeout", type=int, default=1800); p.add_argument("--stall", type=int, default=300)
    p.add_argument("--cwd", default="."); p.add_argument("--wait", action="store_true"); p.set_defaults(fn=cmd_run)
    p = sub.add_parser("list"); p.set_defaults(fn=lambda a: [print(describe(j)) for j in all_jobs()] and 0)
    p = sub.add_parser("status"); p.add_argument("id"); p.set_defaults(fn=lambda a: print(json.dumps(refresh(load(a.id)), indent=1)) or 0)
    p = sub.add_parser("tail"); p.add_argument("id"); p.set_defaults(fn=lambda a: print(tail_text(a.id, 60)) or 0)
    p = sub.add_parser("kill"); p.add_argument("id"); p.set_defaults(fn=lambda a: 0 if request_kill(a.id) else 1)
    p = sub.add_parser("web"); p.add_argument("--port", type=int, default=8765); p.add_argument("--open", action="store_true"); p.set_defaults(fn=cmd_web)
    args = ap.parse_args()
    sys.exit(args.fn(args) or 0)


if __name__ == "__main__":
    main()
