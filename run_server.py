import http.server
import socketserver
import webbrowser
import threading
import time
import sys

PORT = 8000
DIRECTORY = "."

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

def open_browser():
    # Wait 1.5 seconds for the server to spin up, then open browser
    time.sleep(1.5)
    url = f"http://localhost:{PORT}"
    print(f"\nOpening dashboard in your browser: {url}")
    webbrowser.open(url)

def run_server():
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"Server successfully started on port {PORT}.")
        print("Press Ctrl+C to stop the server at any time.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            httpd.shutdown()
            sys.exit(0)

if __name__ == "__main__":
    # Start browser opener in a separate thread
    threading.Thread(target=open_browser, daemon=True).start()
    run_server()
