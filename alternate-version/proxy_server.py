#!/usr/bin/env python3
# CMPT 371 Mini-Project 1
# PROXY SERVER
# George
# Raman

import socket
import threading
import re

# Configuration
PROXY_HOST = '127.0.0.1'
PROXY_PORT = 8888
BUFFER_SIZE = 8192


class HTTPProxyServer:
    """Simple HTTP Proxy Server using raw sockets"""
    
    def __init__(self, host=PROXY_HOST, port=PROXY_PORT):
        self.host = host
        self.port = port
        self.proxy_socket = None
        
    def start(self):
        """Start the proxy server and listen for connections"""
        # Create TCP socket
        self.proxy_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        
        # Allow socket reuse
        self.proxy_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        # Bind socket to address and port
        self.proxy_socket.bind((self.host, self.port))
        
        # Listen for incoming connections
        self.proxy_socket.listen(5)
        
        print(f"[*] Proxy Server started on http://{self.host}:{self.port}")
        print(f"[*] Forwarding requests to target servers")
        print(f"[*] Press Ctrl+C to stop the proxy\n")
        
        try:
            while True:
                # Accept incoming connection from client
                client_socket, client_address = self.proxy_socket.accept()
                print(f"[+] Connection from {client_address[0]}:{client_address[1]}")
                
                # Handle each connection in a separate thread (multi-threading)
                client_thread = threading.Thread(
                    target=self.handle_client,
                    args=(client_socket, client_address)
                )
                client_thread.daemon = True
                client_thread.start()
                
        except KeyboardInterrupt:
            print("\n[*] Shutting down proxy server...")
        finally:
            self.proxy_socket.close()
    
    def handle_client(self, client_socket, client_address):
        """
        Handle client request:
        1. Receive request from client
        2. Parse to extract target server
        3. Forward request to target server
        4. Receive response from target server
        5. Forward response back to client
        """
        try:
            # Receive request from client
            request_data = client_socket.recv(BUFFER_SIZE)
            
            if not request_data:
                return
            
            # Decode request to parse it
            request_str = request_data.decode('utf-8', errors='ignore')
            
            print(f"\n[CLIENT REQUEST from {client_address[0]}]")
            print(request_str.split('\r\n')[0])  # Print request line
            
            # Extract target host and port from request
            target_host, target_port, modified_request = self.parse_request(request_str)
            
            if not target_host:
                error_response = self.generate_error_response(
                    400, 
                    "Bad Request", 
                    "Could not parse target host from request"
                )
                client_socket.sendall(error_response.encode('utf-8'))
                return
            
            print(f"[FORWARDING TO] {target_host}:{target_port}")
            
            # Connect to target server
            target_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            target_socket.settimeout(10)  # 10 second timeout
            
            try:
                target_socket.connect((target_host, target_port))
                
                # Send modified request to target server
                target_socket.sendall(modified_request.encode('utf-8'))
                
                # Receive response from target server and forward to client
                while True:
                    response_data = target_socket.recv(BUFFER_SIZE)
                    if not response_data:
                        break
                    client_socket.sendall(response_data)
                
                print(f"[COMPLETED] Request forwarded and response returned")
                
            except socket.timeout:
                print(f"[ERROR] Connection to {target_host}:{target_port} timed out")
                error_response = self.generate_error_response(
                    504,
                    "Gateway Timeout",
                    f"Connection to {target_host} timed out"
                )
                client_socket.sendall(error_response.encode('utf-8'))
                
            except socket.gaierror:
                print(f"[ERROR] Could not resolve host: {target_host}")
                error_response = self.generate_error_response(
                    502,
                    "Bad Gateway",
                    f"Could not resolve host: {target_host}"
                )
                client_socket.sendall(error_response.encode('utf-8'))
                
            except ConnectionRefusedError:
                print(f"[ERROR] Connection refused by {target_host}:{target_port}")
                error_response = self.generate_error_response(
                    502,
                    "Bad Gateway",
                    f"Connection refused by {target_host}:{target_port}"
                )
                client_socket.sendall(error_response.encode('utf-8'))
                
            finally:
                target_socket.close()
                
        except Exception as e:
            print(f"[ERROR] {str(e)}")
            try:
                error_response = self.generate_error_response(
                    500,
                    "Internal Server Error",
                    str(e)
                )
                client_socket.sendall(error_response.encode('utf-8'))
            except:
                pass
        finally:
            client_socket.close()
    
    def parse_request(self, request_str):
        """
        Parse HTTP request to extract target host and port
        Returns: (host, port, modified_request)
        """
        lines = request_str.split('\r\n')
        request_line = lines[0]
        
        # Parse request line: METHOD URL VERSION
        parts = request_line.split()
        if len(parts) < 3:
            return None, None, None
        
        method, url, version = parts[0], parts[1], parts[2]
        
        # Extract host and port from URL or Host header
        target_host = None
        target_port = 80
        modified_url = url
        
        # Check if URL is absolute (includes http://)
        if url.startswith('http://'):
            # Parse absolute URL: http://host:port/path
            match = re.match(r'http://([^:/]+)(?::(\d+))?(/.*)?', url)
            if match:
                target_host = match.group(1)
                if match.group(2):
                    target_port = int(match.group(2))
                modified_url = match.group(3) if match.group(3) else '/'
        
        # If host not in URL, check Host header
        if not target_host:
            for line in lines[1:]:
                if line.lower().startswith('host:'):
                    host_value = line.split(':', 1)[1].strip()
                    if ':' in host_value:
                        target_host, port_str = host_value.split(':', 1)
                        target_port = int(port_str)
                    else:
                        target_host = host_value
                    break
        
        # Reconstruct request with relative URL for target server
        modified_lines = [f"{method} {modified_url} {version}"]
        
        # Copy headers (modify Host header if needed)
        host_header_found = False
        for line in lines[1:]:
            if line.lower().startswith('host:'):
                host_header_found = True
                modified_lines.append(f"Host: {target_host}:{target_port}" if target_port != 80 else f"Host: {target_host}")
            elif line.lower().startswith('proxy-connection:'):
                # Replace Proxy-Connection with Connection
                modified_lines.append('Connection: close')
            elif line.strip():
                modified_lines.append(line)
        
        # Ensure Host header exists
        if not host_header_found and target_host:
            modified_lines.insert(1, f"Host: {target_host}:{target_port}" if target_port != 80 else f"Host: {target_host}")
        
        modified_request = '\r\n'.join(modified_lines) + '\r\n\r\n'
        
        return target_host, target_port, modified_request
    
    def generate_error_response(self, status_code, status_text, message):
        """Generate HTTP error response"""
        body = f"""<!DOCTYPE html>
<html>
<head>
    <title>{status_code} {status_text}</title>
</head>
<body>
    <h1>{status_code} {status_text}</h1>
    <p>{message}</p>
    <hr>
    <p><em>CMPT371-ProxyServer/1.0</em></p>
</body>
</html>"""
        
        response = f"HTTP/1.1 {status_code} {status_text}\r\n"
        response += "Server: CMPT371-ProxyServer/1.0\r\n"
        response += "Content-Type: text/html\r\n"
        response += f"Content-Length: {len(body)}\r\n"
        response += "Connection: close\r\n"
        response += "\r\n"
        response += body
        
        return response


if __name__ == "__main__":
    # Create and start the proxy server
    proxy = HTTPProxyServer()
    proxy.start()