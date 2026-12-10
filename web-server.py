#!/usr/bin/env python3
# CMPT 371 Mini-Project 1
# WEB SERVER
# George
# Raman
# MP Group 42

import socket
import threading
import os
from datetime import datetime
import time

#configuariton details
HOST = "127.0.0.1" #ip address for localhost
PORT = 8080 #browser will hit http://127.0.0.1:8080/
WEB_ROOT = os.path.dirname(os.path.abspath(__file__)) #use files from here

def format_http_date(ts):
    date = datetime.utcfromtimestamp(ts)
    return date.strftime("%a, %d %b %Y %H:%M:%S GMT")
#turn unix timestamp into HTTP date format, ex: "Tue, 28 Oct 2025 19:23:00 GMT"
# used for Date header and Last-Modified


#parse http date header from the browser (if-modified-since)
def parse_http_date(date_str):
    formats = [
        "%a, %d %b %Y %H:%M:%S GMT", #RFC 1123
        "%A, %d-%b-%y %H:%M:%S GMT", # RFC 850
        "%a %b %d %H:%M:%S %Y", ##asctime()
    ]
    for f in formats:
        try:
            date = datetime.strptime(date_str, f)
            return date.timestamp()
        except Exception:
            pass
    raise ValueError("cannot parse http date: " + date_str)
    ###this is for caching/304 Not Modified


#guess content type from file
def get_content_type(path):
    extension = os.path.splitext(path)[1].lower()
    table = {
        ".html": "text/html",
        ".htm":  "text/html",
        ".txt":  "text/plain",
        ".css":  "text/css",
        ".js":   "application/javascript",
        ".json": "application/json",
        ".jpg":  "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png":  "image/png",
        ".gif":  "image/gif",
    }
    return table.get(extension, "application/octet-stream")


#outputs tiny HTML page for error responses
def generate_error_page(status_code, status_text):
    return f"""<!DOCTYPE html>
<html>
<head><title>{status_code} {status_text}</title></head>
<body>
    <h1>{status_code} {status_text}</h1>
    <p>The server encountered an error processing your request.</p>
    <hr>
    <p><em>CMPT371-WebServer/1.0</em></p>
</body>
</html>"""
# used for clean output in reports


#helper function that writes HTTP status codes
# built upoin initial hardocded reposnse values for each msg type
def build_response(status_code, status_text, body="", extra_headers=None):
    
    #status line
    response = f"HTTP/1.1 {status_code} {status_text}\r\n"
    response += f"Date: {format_http_date(time.time())}\r\n"
    response += "Server: CMPT371-WebServer/1.0\r\n"
    response += "Connection: close\r\n"

    #for additional headers caller wants
    if extra_headers:
        for k, v in extra_headers.items():
            response += f"{k}: {v}\r\n"

    #304 Not Modified, when returning 304, we should not send a body or content
    if status_code == 304:
        response += "\r\n"
        return response

    # normal cases - 200, 404, 403
    if not body:
        # if no body provided it generates a simple html error body
        body = generate_error_page(status_code, status_text)

    #know the body text so we can say how long it is
    response += f"Content-Length: {len(body)}\r\n"

    # if caller didnt explicitly say content type assume html
    if not (extra_headers and "Content-Type" in extra_headers):
        response += "Content-Type: text/html\r\n"

    #blank line means end of headers
    response += "\r\n"

    #add the actual body content
    response += body
    return response

# parses what browser sends, figures out what to return
def process_request(raw_request):
    try:
        #split htttp request by crlf
        lines = raw_request.split("\r\n")
        request_line = lines[0]

        # request line ---> "GET /something HTTP/1.1"
        parts = request_line.split()
        if len(parts) < 3:
            # malformed request line
            return build_response(400, "BAD REQUEST")

        method, path, version = parts[0], parts[1], parts[2]

        #parse headers into dict for convenience
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        print(f"    {method} {path} {version}") #for report purposes

        #only allow GET for this assignment, everything else -> 405 
        if method != "GET":
            return build_response(405, "METHOD NOT ALLOWED")
                    # this was added because I tried POST in curl and it blew up


        #if browser tries HTTP/2.0 or something weird, reject it
        if version not in ["HTTP/1.0", "HTTP/1.1"]:
            return build_response(
                505, "HTTP Version Not Supported", f"Server only supports HTTP/1.0 and HTTP/1.1, not {version}",
            )

        # SECURITY CHECK: traversal attempt with ".."
        if ".." in path:
            return build_response(
                403, "Forbidden", "Directory traversal is not allowed",
            )

        # map the URL path (like "/test.html") to an actual file on disk
        if path == "/": # if you just hit "/" with no filename, serve test.html as default
            file_path = os.path.join(WEB_ROOT, "test.html")
        else:
            # strip the leading "/" so join() doesn't ignore WEB_ROOT
            file_path = os.path.join(WEB_ROOT, path.lstrip("/"))

        #normalize path to clean up any "a/b/../c" style tricks
        file_path = os.path.normpath(file_path)

        #SECURITY CHECK, make sure the normalized path is still inside WEB_ROOT
        # otherwise someone could try to break out and read /etc/passwd etc
        if not file_path.startswith(WEB_ROOT):
            return build_response(
                403, "Forbidden", "Access outside web root is forbidden",
            )

        #404 Not Found, if the file just does NOT exist
        if not os.path.exists(file_path) or not os.path.isfile(file_path):
            return build_response(
                404, "Not Found", f"The requested resource {path} was not found on this server",
            )

        # file exists and is allowed to be read
        file_mtime = os.path.getmtime(file_path)
        file_mtime_str = format_http_date(file_mtime)

        #304 Not Modified:
        if "if-modified-since" in headers:
            try:
                client_time = parse_http_date(headers["if-modified-since"])
                if file_mtime <= client_time:
                    return build_response(
                        304, "Not Modified", body="",  #304 response do NOT send body
                        extra_headers={
                            "Last-Modified": file_mtime_str
                        },
                    )
            except Exception:
                # if date header is garbage, ignore it and just send 200
                pass

        # 200 OK normal case, read file and send it
        with open(file_path, "r") as f:
            body_data = f.read()

        ctype = get_content_type(file_path)

        return build_response(
            200, "OK", body_data,
            extra_headers={
                "Content-Type": ctype, "Last-Modified": file_mtime_str,
            },
        )

    except Exception as e:
        #if anything blows up above, at least answer 500 so the browser doesn't just sit there loading forever.
        print(f"[ERROR in process_request] {e}")
        return build_response(500, "INTERNAL SERRVER ERROR")


#this function handles client connection
def handle_client(conn, addr):
    
    try:
        req_bytes = conn.recv(4096)
        if not req_bytes:
            return

        req_text = req_bytes.decode("utf-8", errors="replace")

        #for debugging
        first_line = req_text.split("\r\n")[0] if "\r\n" in req_text else req_text[:80]
        print(f"\n[REQUEST from {addr[0]}] {first_line}")

        resp_text = process_request(req_text) # figure out what response to send
        conn.sendall(resp_text.encode("utf-8")) #send it back to the browser


    except Exception as e:
        print(f"[handle_client error] {e}")
        fallback = build_response(500, "Internal Server Error")
        try:
            conn.sendall(fallback.encode("utf-8"))
        except Exception:
            pass
    finally:
        conn.close()

def start_server():
    
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    #let me restart without "address already in use"
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server_sock.bind((HOST, PORT))
    server_sock.listen(5)

    print(f"Web Server running on http://{HOST}:{PORT}")
    print(f"    Serving files from {WEB_ROOT}")
    print("     Ctrl+C to stop\n")

    try:
        while True:
            conn, addr = server_sock.accept()
            print(f"    Connection from {addr[0]}:{addr[1]}")
            # spawn a thread for this client, daemon=True means threads will auto-exit when main exits.
            t = threading.Thread(target=handle_client, args=(conn, addr))
            t.daemon = True
            t.start()

    except KeyboardInterrupt:
        print("\n!!! shutting down server !!!")

    finally:
        server_sock.close()

if __name__ == "__main__":
    # test path: http://127.0.0.1:8080/test.html, should give 200 OK + contents of test.html
    start_server()
