#!/usr/bin/env python3
# CMPT 371 Mini-Project 1
# WEB SERVER
# George
# Raman

import socket
import threading
import os
from datetime import datetime
import time

# Configuration
HOST = '127.0.0.1'
PORT = 8080
WEB_ROOT = os.path.dirname(os.path.abspath(__file__))  # Current directory as web root


class HTTPServer:
    """Simple HTTP Web Server using raw sockets"""
    
    def __init__(self, host=HOST, port=PORT):
        self.host = host
        self.port = port
        self.server_socket = None
        
    def start(self):
        """Start the web server and listen for connections"""
        # Create TCP socket
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        
        # Allow socket reuse (helps with quick restart during development)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        # Bind socket to address and port
        self.server_socket.bind((self.host, self.port))
        
        # Listen for incoming connections (backlog of 5)
        self.server_socket.listen(5)
        
        print(f"[*] Web Server started on http://{self.host}:{self.port}")
        print(f"[*] Web root directory: {WEB_ROOT}")
        print(f"[*] Press Ctrl+C to stop the server\n")
        
        try:
            while True:
                # Accept incoming connection
                client_socket, client_address = self.server_socket.accept()
                print(f"[+] Connection from {client_address[0]}:{client_address[1]}")
                
                # Handle each connection in a separate thread (multi-threading)
                client_thread = threading.Thread(
                    target=self.handle_client,
                    args=(client_socket, client_address)
                )
                client_thread.daemon = True  # Thread dies when main thread dies
                client_thread.start()
                
        except KeyboardInterrupt:
            print("\n[*] Shutting down server...")
        finally:
            self.server_socket.close()
    
    def handle_client(self, client_socket, client_address):
        """Handle individual client request"""
        try:
            # Receive request from client (max 4096 bytes)
            request_data = client_socket.recv(4096).decode('utf-8')
            
            if not request_data:
                return
            
            print(f"\n[REQUEST from {client_address[0]}]")
            print(request_data[:200])  # Print first 200 chars
            
            # Parse and process the request
            response = self.process_request(request_data)
            
            # Send response back to client
            client_socket.sendall(response.encode('utf-8'))
            
        except Exception as e:
            print(f"[ERROR] {str(e)}")
        finally:
            client_socket.close()
    
    def process_request(self, request_data):
        """Parse HTTP request and generate appropriate response"""
        try:
            # Parse request line (first line of HTTP request)
            lines = request_data.split('\r\n')
            request_line = lines[0]
            
            # Parse: METHOD PATH VERSION
            parts = request_line.split()
            if len(parts) < 3:
                return self.generate_response(400, "Bad Request")
            
            method, path, version = parts[0], parts[1], parts[2]
            
            # Parse headers into dictionary
            headers = {}
            for line in lines[1:]:
                if ':' in line:
                    key, value = line.split(':', 1)
                    headers[key.strip().lower()] = value.strip()
            
            print(f"    Method: {method}, Path: {path}, Version: {version}")
            
            # STATUS CODE 505: HTTP Version Not Supported
            # Only support HTTP/1.0 and HTTP/1.1
            if version not in ['HTTP/1.0', 'HTTP/1.1']:
                return self.generate_response(
                    505, 
                    "HTTP Version Not Supported",
                    f"Server only supports HTTP/1.0 and HTTP/1.1, not {version}"
                )
            
            # Only handle GET requests for this assignment
            if method != 'GET':
                return self.generate_response(405, "Method Not Allowed")
            
            # STATUS CODE 403: Forbidden (Directory Traversal)
            # Check for directory traversal attempts FIRST (before any path operations)
            if '..' in path:
                return self.generate_response(
                    403,
                    "Forbidden",
                    "Directory traversal is not allowed"
                )
            
            # Construct file path
            # Remove leading '/' and construct full path
            if path == '/':
                file_path = os.path.join(WEB_ROOT, 'test.html')
            else:
                file_path = os.path.join(WEB_ROOT, path.lstrip('/'))
            
            # Normalize path and ensure it's within web root (security check)
            file_path = os.path.normpath(file_path)
            if not file_path.startswith(WEB_ROOT):
                return self.generate_response(
                    403,
                    "Forbidden",
                    "Access outside web root is forbidden"
                )
            
            # STATUS CODE 404: Not Found
            # Check if file exists
            if not os.path.exists(file_path) or not os.path.isfile(file_path):
                return self.generate_response(
                    404,
                    "Not Found",
                    f"The requested resource {path} was not found on this server"
                )
            
            # Get file modification time
            file_mtime = os.path.getmtime(file_path)
            file_mtime_str = self.format_http_date(file_mtime)
            
            # STATUS CODE 304: Not Modified
            # Check If-Modified-Since header
            if 'if-modified-since' in headers:
                client_time_str = headers['if-modified-since']
                try:
                    client_time = self.parse_http_date(client_time_str)
                    # If file hasn't been modified since client's cached version
                    if file_mtime <= client_time:
                        return self.generate_response(
                            304,
                            "Not Modified",
                            "",
                            {"Last-Modified": file_mtime_str}
                        )
                except:
                    pass  # If date parsing fails, continue to send full response
            
            # STATUS CODE 200: OK
            # Read file content
            with open(file_path, 'r') as f:
                content = f.read()
            
            # Determine content type
            content_type = self.get_content_type(file_path)
            
            # Generate 200 OK response with file content
            return self.generate_response(
                200,
                "OK",
                content,
                {
                    "Content-Type": content_type,
                    "Last-Modified": file_mtime_str
                }
            )
            
        except Exception as e:
            print(f"[ERROR] Error processing request: {str(e)}")
            return self.generate_response(500, "Internal Server Error")
    
    def generate_response(self, status_code, status_text, body="", extra_headers=None):
        """Generate HTTP response with given status code"""
        # Status line
        response = f"HTTP/1.1 {status_code} {status_text}\r\n"
        
        # Common headers
        response += f"Date: {self.format_http_date(time.time())}\r\n"
        response += "Server: CMPT371-WebServer/1.0\r\n"
        response += "Connection: close\r\n"
        
        # Add extra headers if provided
        if extra_headers:
            for key, value in extra_headers.items():
                response += f"{key}: {value}\r\n"
        
        # For 304, don't send Content-Length or body
        if status_code == 304:
            response += "\r\n"
            print(f"    Response: {status_code} {status_text}")
            return response
        
        # Add content length and body for other responses
        if body:
            response += f"Content-Length: {len(body)}\r\n"
        else:
            # Generate default error page if no body provided
            body = self.generate_error_page(status_code, status_text)
            response += "Content-Type: text/html\r\n"
            response += f"Content-Length: {len(body)}\r\n"
        
        # Empty line separates headers from body
        response += "\r\n"
        
        # Add body
        response += body
        
        print(f"    Response: {status_code} {status_text}")
        return response
    
    def generate_error_page(self, status_code, status_text):
        """Generate HTML error page"""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>{status_code} {status_text}</title>
</head>
<body>
    <h1>{status_code} {status_text}</h1>
    <p>The server encountered an error processing your request.</p>
    <hr>
    <p><em>CMPT371-WebServer/1.0</em></p>
</body>
</html>"""
        return html
    
    def get_content_type(self, file_path):
        """Determine content type based on file extension"""
        ext = os.path.splitext(file_path)[1].lower()
        content_types = {
            '.html': 'text/html',
            '.htm': 'text/html',
            '.txt': 'text/plain',
            '.css': 'text/css',
            '.js': 'application/javascript',
            '.json': 'application/json',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
        }
        return content_types.get(ext, 'application/octet-stream')
    
    def format_http_date(self, timestamp):
        """Format timestamp as HTTP date string"""
        dt = datetime.utcfromtimestamp(timestamp)
        return dt.strftime('%a, %d %b %Y %H:%M:%S GMT')
    
    def parse_http_date(self, date_str):
        """Parse HTTP date string to timestamp"""
        formats = [
            '%a, %d %b %Y %H:%M:%S GMT',  # RFC 1123
            '%A, %d-%b-%y %H:%M:%S GMT',  # RFC 850
            '%a %b %d %H:%M:%S %Y',       # ANSI C
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.timestamp()
            except:
                continue
        raise ValueError(f"Cannot parse date: {date_str}")


if __name__ == "__main__":
    # Create and start the server
    server = HTTPServer()
    server.start()