import os
import threading
import socket
import time
from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

class ThreadedHTTPServer:
    def __init__(self, directory: Path):
        self.directory = directory
        self.server = None
        self.port = None
        self.thread = None

    def start(self) -> int:
        # Find a free port
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(('127.0.0.1', 0))
        self.port = s.getsockname()[1]
        s.close()

        # Custom handler to serve files from directory and disable logging
        directory_str = str(self.directory)
        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=directory_str, **kwargs)
            def log_message(self, format, *args):
                pass  # suppress logging to stdout

        self.server = HTTPServer(('127.0.0.1', self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.port

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


def generate_html(glb_url: str, camera_orbit: str, width: int, height: int, exposure: float = 0.92) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/2.0.0/model-viewer.min.js"></script>
        <style>
          body {{
            margin: 0;
            background-color: transparent;
            overflow: hidden;
          }}
          model-viewer {{
            --progress-bar-color: transparent;
            width: {width}px;
            height: {height}px;
          }}
        </style>
      </head>
      <body>
        <model-viewer
          id="snapshot-viewer"
          src="{glb_url}"
          style="background-color: rgba(0, 0, 0, 0);"
          interaction-prompt="none"
          camera-orbit="{camera_orbit}"
          exposure="{exposure}"
          environment-image="neutral"
          shadow-intensity="1.2"
          shadow-softness="1.0"
          interpolation-decay="0"
        />
      </body>
    </html>
    """


def render_glb_screenshot(
    glb_path: Path,
    output_path: Path,
    camera_orbit: str,
    width: int = 1024,
    height: int = 1024,
    exposure: float = 0.92,
    timeout_ms: int = 30000
) -> bool:
    """
    Renders a GLB model view to a transparent PNG using headless Chromium and Playwright.
    """
    glb_path = Path(glb_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Start the HTTP server in the directory containing the GLB
    server = ThreadedHTTPServer(glb_path.parent)
    port = server.start()

    # To avoid CORS, write the html file to the same directory and request it via localhost
    html_file = glb_path.parent / f"_viewer_{port}.html"
    # Use relative GLB path to avoid cross-origin checks
    html_content = generate_html(glb_path.name, camera_orbit, width, height, exposure)
    html_file.write_text(html_content, encoding="utf-8")

    success = False
    try:
        with sync_playwright() as p:
            # Launch headless browser (using software CPU rasterization args)
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    # "--enable-gpu",
                    "--disable-dev-shm-usage",
                    "--disable-setuid-sandbox",
                    "--no-zygote"
                ]
            )
            context = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=1.0
            )
            page = context.new_page()

            # Log console and page errors from chromium
            page.on("console", lambda msg: print(f"Browser Console [{msg.type}]: {msg.text}"))
            page.on("pageerror", lambda err: print(f"Browser Page Error: {err}"))

            # Navigate to local page
            page.goto(f"http://127.0.0.1:{port}/{html_file.name}", wait_until="load")

            # Wait for model-viewer to load
            load_script = """
            (async () => {
                const modelViewer = document.getElementById('snapshot-viewer');
                await new Promise((resolve, reject) => {
                    const timeout = setTimeout(() => reject(new Error("Timeout loading model")), %d);
                    if (modelViewer.loaded) {
                        clearTimeout(timeout);
                        resolve();
                    } else {
                        const onLoad = () => {
                            clearTimeout(timeout);
                            modelViewer.removeEventListener('load', onLoad);
                            modelViewer.removeEventListener('poster-dismissed', onLoad);
                            resolve();
                        };
                        modelViewer.addEventListener('load', onLoad);
                        modelViewer.addEventListener('poster-dismissed', onLoad);
                    }
                });
                // Wait 3 frames for rendering to stabilize
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))));
            })()
            """ % timeout_ms

            page.evaluate(load_script)

            # Capture screenshot
            page.screenshot(
                path=str(output_path),
                omit_background=True,
                type="png"
            )
            success = True
            browser.close()
    except Exception as e:
        print(f"Error rendering screenshot for {glb_path.name}: {e}")
    finally:
        server.stop()
        if 'html_file' in locals() and html_file.exists():
            try:
                html_file.unlink()
            except Exception as e:
                print(f"Error removing temporary HTML file: {e}")

    return success


def render_views_playwright(
    glb_path: Path,
    out_dir: Path,
    width: int = 1024,
    height: int = 1024,
    exposure: float = 0.92,
    timeout_ms: int = 30000
) -> list[Path]:
    """
    Renders 7 standard views of the GLB model using a single Chromium instance and returns the list of paths.
    """
    glb_path = Path(glb_path).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Start the HTTP server in the directory containing the GLB
    server = ThreadedHTTPServer(glb_path.parent)
    port = server.start()

    # Define the 7 views we want to render
    views = [
        ("34_front", "315deg 70deg auto"),
        ("lateral", "270deg 90deg auto"),
        ("medial", "90deg 90deg auto"),
        ("front", "0deg 90deg auto"),
        ("rear", "180deg 90deg auto"),
        ("top", "0deg 0deg auto"),
        ("bottom", "0deg 180deg auto"),
    ]

    # Write the html file locally to avoid CORS
    html_file = glb_path.parent / f"_viewer_{port}.html"
    # Start with the first view's orbit
    html_content = generate_html(glb_path.name, views[0][1], width, height, exposure)
    html_file.write_text(html_content, encoding="utf-8")

    paths: list[Path] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--enable-gpu",
                    "--disable-dev-shm-usage",
                    "--disable-setuid-sandbox",
                    "--no-zygote"
                ]
            )
            context = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=1.0
            )
            page = context.new_page()

            # Log console and page errors from chromium
            page.on("console", lambda msg: print(f"Browser Console [{msg.type}]: {msg.text}"))
            page.on("pageerror", lambda err: print(f"Browser Page Error: {err}"))

            # Navigate to local page
            page.goto(f"http://127.0.0.1:{port}/{html_file.name}", wait_until="load")

            # Wait for model-viewer to load initially
            load_script = """
            (async () => {
                const modelViewer = document.getElementById('snapshot-viewer');
                await new Promise((resolve, reject) => {
                    const timeout = setTimeout(() => reject(new Error("Timeout loading model")), %d);
                    if (modelViewer.loaded) {
                        clearTimeout(timeout);
                        resolve();
                    } else {
                        const onLoad = () => {
                            clearTimeout(timeout);
                            modelViewer.removeEventListener('load', onLoad);
                            modelViewer.removeEventListener('poster-dismissed', onLoad);
                            resolve();
                        };
                        modelViewer.addEventListener('load', onLoad);
                        modelViewer.addEventListener('poster-dismissed', onLoad);
                    }
                });
                // Wait 3 frames for rendering to stabilize
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))));
            })()
            """ % timeout_ms

            page.evaluate(load_script)

            # Now capture each view sequentially
            for suffix, camera_orbit in views:
                out_path = out_dir / f"render_{suffix}.png"
                
                # Update camera orbit dynamically
                update_script = f"""
                (async () => {{
                    const modelViewer = document.getElementById('snapshot-viewer');
                    modelViewer.cameraOrbit = "{camera_orbit}";
                    // Wait 3 frames for camera movement to update and render
                    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))));
                }})()
                """
                page.evaluate(update_script)

                # Capture screenshot
                page.screenshot(
                    path=str(out_path),
                    omit_background=True,
                    type="png"
                )
                paths.append(out_path)
                print(f"  Rendered (Playwright PBR): {out_path.name}")

            browser.close()
    except Exception as e:
        print(f"Error rendering views for {glb_path.name}: {e}")
    finally:
        server.stop()
        if 'html_file' in locals() and html_file.exists():
            try:
                html_file.unlink()
            except Exception as e:
                print(f"Error removing temporary HTML file: {e}")

    return paths
