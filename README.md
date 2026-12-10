# HTTP web server and proxy

A small HTTP/1.1 web server and a forwarding proxy, written from scratch on raw Python sockets. No web framework, no third-party packages.

Pair project for CMPT 371 (Data Communications and Networking) at SFU, Fall 2025. Mini-Project 1, by George and Raman.

## What it does

**Web server** (`web-server.py`, port 8080). Parses the request line and headers itself and serves files from its own folder. `/` serves `test.html`. It answers with the right status code for each case:

| Status | When |
|---|---|
| 200 OK | the file exists, sent with `Content-Type` and `Last-Modified` |
| 304 Not Modified | the browser's `If-Modified-Since` is at or after the file's last change, so no body is sent |
| 400 Bad Request | the request line doesn't parse |
| 403 Forbidden | the path tries to leave the web root (`/../`) |
| 404 Not Found | no such file |
| 405 Method Not Allowed | anything other than GET |
| 505 HTTP Version Not Supported | anything other than HTTP/1.0 or 1.1 |
| 500 Internal Server Error | something broke while building the response |

Each connection gets its own thread, so a slow client doesn't block the others.

**Proxy** (`proxy-server.py`, port 8888). Takes a request from a browser or `curl`, works out the target host and port from the absolute URL or the `Host` header, opens its own connection to that server, forwards the request and streams the reply back. If it can't reach the target it answers with its own error page. It handles plain HTTP only (no `CONNECT`, so no HTTPS).

## Run it

Python 3.8 or newer, nothing to install.

```bash
git clone https://github.com/georgehinta/http-server-and-proxy
cd http-server-and-proxy
python web-server.py        # terminal 1: http://127.0.0.1:8080/
python proxy-server.py      # terminal 2: proxy on 127.0.0.1:8888
```

Then in a third terminal:

```bash
curl -i http://127.0.0.1:8080/test.html                          # 200 from the server
curl -i -x http://127.0.0.1:8888 http://127.0.0.1:8080/test.html  # same page through the proxy
curl -i -x http://127.0.0.1:8888 http://example.com/               # a real site through the proxy
```

The ports are set at the top of each file (`PORT` and `PROXY_PORT`). If something else on your machine already uses 8080 or 8888, change them there.

## Test it

```bash
python smoke_test.py               # main version
python smoke_test.py --alternate   # the version in alternate-version/
```

The smoke test copies the two programs to a temp folder, moves them onto free ports, starts both and sends raw HTTP requests for every status code above, plus two requests through the proxy. Both versions pass all 9 checks.

## What's in here

| Path | What it is |
|---|---|
| `web-server.py`, `proxy-server.py` | The version with our group header |
| `test.html` | The page the server hands out by default |
| `alternate-version/` | A class-based version of the same two programs that was in the same project folder. Same features, same ports. |
| `examples/` | Two copies of example.com saved after fetching it through the proxy during testing (UTF-16, saved from PowerShell) |
| `smoke_test.py` | The test described above, added for this public copy |

## Notes

- The code is as we handed it in. For this copy I only moved files into folders and added `smoke_test.py`, this README and `.gitignore`. Student numbers were removed from the file headers.
- The Wireshark captures we made for the write-up are not included.
