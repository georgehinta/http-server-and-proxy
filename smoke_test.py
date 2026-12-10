#!/usr/bin/env python3
"""Smoke test for the web server and proxy.

Copies a server/proxy pair and test.html into a temp folder, moves them onto
free ports (so it works even if something else already uses 8080 or 8888),
starts both, and sends raw HTTP requests to check each status code.

    python smoke_test.py              # the main version
    python smoke_test.py --alternate  # the class-based version in alternate-version/
"""

import argparse
import email.utils
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def request(port, text):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(text.encode())
        data = b""
        while True:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            data += chunk
            if data.startswith(b"HTTP/1.1 304") and b"\r\n\r\n" in data:
                break
    return data.decode(errors="replace")


def wait_for(port):
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"nothing listening on port {port}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--alternate", action="store_true", help="test alternate-version/")
    args = parser.parse_args()

    if args.alternate:
        src, web, proxy = os.path.join(ROOT, "alternate-version"), "web_server.py", "proxy_server.py"
    else:
        src, web, proxy = ROOT, "web-server.py", "proxy-server.py"

    web_port, proxy_port = free_port(), free_port()
    tmp = tempfile.mkdtemp(prefix="http-smoke-")
    procs = []
    try:
        for name in (web, proxy, "test.html"):
            shutil.copy2(os.path.join(src, name), tmp)
        for name in (web, proxy):
            path = os.path.join(tmp, name)
            with open(path, encoding="utf-8") as f:
                code = f.read().replace("8080", str(web_port)).replace("8888", str(proxy_port))
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)

        for name in (web, proxy):
            procs.append(subprocess.Popen([sys.executable, os.path.join(tmp, name)],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait_for(web_port)
        wait_for(proxy_port)

        mtime = os.path.getmtime(os.path.join(tmp, "test.html"))
        later = email.utils.formatdate(mtime + 3600, usegmt=True)
        end = "Host: 127.0.0.1\r\nConnection: close\r\n\r\n"
        target = f"http://127.0.0.1:{web_port}"
        checks = [
            ("GET /test.html", web_port, "GET /test.html HTTP/1.1\r\n" + end, "Your Web Server is Working"),
            ("If-Modified-Since", web_port, f"GET /test.html HTTP/1.1\r\nIf-Modified-Since: {later}\r\n" + end, "HTTP/1.1 304"),
            ("missing file", web_port, "GET /nope.html HTTP/1.1\r\n" + end, "HTTP/1.1 404"),
            ("POST", web_port, "POST /test.html HTTP/1.1\r\nContent-Length: 0\r\n" + end, "HTTP/1.1 405"),
            ("bad request line", web_port, "NONSENSE\r\n\r\n", "HTTP/1.1 400"),
            ("path outside web root", web_port, "GET /../secret HTTP/1.1\r\n" + end, "HTTP/1.1 403"),
            ("HTTP/2.0", web_port, "GET /test.html HTTP/2.0\r\n" + end, "HTTP/1.1 505"),
            ("proxy GET", proxy_port, f"GET {target}/test.html HTTP/1.1\r\n" + end, "Your Web Server is Working"),
            ("proxy passes 404 through", proxy_port, f"GET {target}/nope.html HTTP/1.1\r\n" + end, "HTTP/1.1 404"),
        ]
        failed = 0
        for name, port, text, want in checks:
            reply = request(port, text)
            ok = want in reply
            failed += not ok
            first = reply.split("\r\n", 1)[0] if reply else "(no response)"
            print(f"{'PASS' if ok else 'FAIL'}  {name}: {first}")
        print("all checks passed" if not failed else f"{failed} check(s) failed")
        return 1 if failed else 0
    finally:
        for p in procs:
            p.kill()
            p.wait()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
