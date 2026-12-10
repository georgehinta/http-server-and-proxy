#!/usr/bin/env python3
# CMPT 371 Mini-Project 1
# PROXY SERVER
# George
# Raman
# MP Group 42

import socket
import threading
import re

#config details
PROXY_HOST = "127.0.0.1" #listen localhost
PROXY_PORT = 8888 # configure browser/curl to use this as HTTP proxy
BUFFER_SIZE = 8192 # how much we read forward per recv()

#generate an HTTP error response from the proxy itself
def generate_proxy_error(status_code, status_text, message):
    body = f"""<!DOCTYPE html>
<html>
<head><title>{status_code} {status_text}</title></head>
<body>
    <h1>{status_code} {status_text}</h1>
    <p>{message}</p>
    <hr>
    <p><em>CMPT371-ProxyServer/1.0</em></p>
</body>
</html>"""

    # build HTTP/1.1 response
    lines = []
    lines.append(f"HTTP/1.1 {status_code} {status_text}")
    lines.append("Server: CMPT371-ProxyServer/1.0")
    lines.append("Content-Type: text/html")
    lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    lines.append("")
    lines.append(body)
    return "\r\n".join(lines)

def parse_client_request(request_text):

    # split request into lines
    lines = request_text.split("\r\n")
    if not lines:
        return None, None, None

    # first line should be like: GET http://example.com/foo/bar HTTP/1.1
    request_line = lines[0]
    parts = request_line.split()

    if len(parts) < 3:
        return None, None, None

    method, url, version = parts[0], parts[1], parts[2]

    target_host = None
    target_port = 80  #default HTTP port
    rewritten_path = url

    #URL is absolute/clear
    if url.startswith("http://"):
        m = re.match(r"http://([^:/]+)(?::(\d+))?(/.*)?", url)
        if m:
            target_host = m.group(1)
            if m.group(2):
                target_port = int(m.group(2))
            rewritten_path = m.group(3) if m.group(3) else "/"

    # we didn't get host from the URL, fall back to host
    if not target_host:
        for header_line in lines[1:]:
            if header_line.lower().startswith("host:"):
                host_value = header_line.split(":", 1)[1].strip()
                if ":" in host_value:
                    h, p = host_value.split(":", 1)
                    target_host = h
                    target_port = int(p)
                else:
                    target_host = host_value
                break

    #if we still don't have a host, we can NOT forward
    if not target_host:
        return None, None, None

    #now rewrite the request so it can be sent to the real destination server
    new_lines = [f"{method} {rewritten_path} {version}"]

    saw_host = False
    for header_line in lines[1:]:
        low = header_line.lower()

        if low.startswith("host:"):
            saw_host = True
            # normalize host header, add port if non-80
            if target_port != 80:
                new_lines.append(f"Host: {target_host}:{target_port}")
            else:
                new_lines.append(f"Host: {target_host}")

        elif low.startswith("proxy-connection:"):
            new_lines.append("Connection: close")

        elif header_line.strip():
            # keep all other headers unless it's an empty line
            new_lines.append(header_line)

    #if original request didn't even have host header, inject one
    if not saw_host:
        if target_port != 80:
            new_lines.insert(1, f"Host: {target_host}:{target_port}")
        else:
            new_lines.insert(1, f"Host: {target_host}")

    upstream_request = "\r\n".join(new_lines) + "\r\n\r\n"

    return target_host, target_port, upstream_request

#this handles incoming browser connection to proxy
def handle_proxy_client(client_sock, client_addr):
    
    try:
        #read the browser's request (first chunk)
        request_data = client_sock.recv(BUFFER_SIZE)
        if not request_data:
            return

        request_text = request_data.decode("utf-8", errors="ignore")

        # log first line for debugging/report purposes
        first_line = request_text.split("\r\n")[0] if "\r\n" in request_text else request_text[:80]
        print(f"\n[CLIENT {client_addr[0]}] {first_line}")

        #parse and rewrite  request so it's something we can send
        target_host, target_port, upstream_request = parse_client_request(request_text)

        if not target_host: #just stop it target host cannot be figured out
            return

        print(f"[FORWARDING TO] {target_host}:{target_port}")

        # connect to destination server
        upstream_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        upstream_sock.settimeout(10)  #don't hang forever

        upstream_sock.connect((target_host, target_port))
        upstream_sock.sendall(upstream_request.encode("utf-8"))

        while True:
            chunk = upstream_sock.recv(BUFFER_SIZE)
            if not chunk:
                break
            client_sock.sendall(chunk)

        print("[DONE] response relayed to client")

        upstream_sock.close()

    except Exception as e:
        #any other random python error, send 500
        print(f"[proxy error] {e}")
        try:
            error_resp = generate_proxy_error(
                500, "INTERNAL SERVER ERROR", "Proxy encountered an internal error"
            )
            client_sock.sendall(error_resp.encode("utf-8"))
        except Exception:
            pass
    finally:
        client_sock.close()

def start_proxy():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # allow quick restart without TIME_WAIT issues
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    s.bind((PROXY_HOST, PROXY_PORT))
    s.listen(5)

    print(f"Proxy listening on {PROXY_HOST}:{PROXY_PORT}")
    print("     Configure your browser or curl to use this as HTTP proxy")
    print("     Ctrl+C to stop\n")

    try:
        while True:
            client_sock, client_addr = s.accept()
            print(f"    Proxy got connection from {client_addr[0]}:{client_addr[1]}")

            #same thread per client as server model
            t = threading.Thread(target=handle_proxy_client, args=(client_sock, client_addr))
            t.daemon = True
            t.start()

    except KeyboardInterrupt:
        print("\n!!! shutting down proxy !!!")

    finally:
        s.close()

if __name__ == "__main__":
    start_proxy()
