import http.server
import socketserver
import json
import subprocess
import re
import os
import urllib.parse
import time
import threading

PORT = 3000
WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))

layout_cache = {}
screenshot_cache = {}
devices_cache = {"timestamp": 0, "data": []}
cache_lock = threading.Lock()

def run_cmd(cmd, timeout=5):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, shell=True, timeout=timeout)
        return res.stdout.strip()
    except Exception as e:
        return ""

def get_connected_devices():
    now = time.time()
    with cache_lock:
        if now - devices_cache["timestamp"] < 3 and devices_cache["data"]:
            return devices_cache["data"]

    output = run_cmd("adb devices", timeout=3)
    devices = []
    lines = output.splitlines()
    for line in lines[1:]:
        if "\tdevice" in line:
            serial = line.split("\t")[0]
            model_out = run_cmd(f"adb -s {serial} shell getprop ro.product.model", timeout=2)
            size_out = run_cmd(f"adb -s {serial} shell wm size", timeout=2)
            dpi_out = run_cmd(f"adb -s {serial} shell wm density", timeout=2)
            
            m_size = re.search(r'(\d+)x(\d+)', size_out)
            w, h = (int(m_size.group(1)), int(m_size.group(2))) if m_size else (720, 1600)
            
            m_dpi = re.search(r'(\d+)', dpi_out)
            dpi = int(m_dpi.group(1)) if m_dpi else 420
            
            model = model_out if model_out else serial
            devices.append({
                "serial": serial,
                "model": model,
                "width": w,
                "height": h,
                "aspect_ratio": round(w / float(h), 4),
                "dpi": dpi
            })

    with cache_lock:
        devices_cache["timestamp"] = now
        devices_cache["data"] = devices

    return devices

def get_device_screenshot(serial):
    img_filename = f"screencap_{serial.replace('.', '_').replace(':', '_')}.png"
    img_path = os.path.join(WORKSPACE_DIR, img_filename)
    cmd = f"adb -s {serial} exec-out screencap -p > \"{img_path}\""
    subprocess.run(cmd, shell=True, timeout=8)
    return img_path

def get_device_layout(serial):
    now = time.time()
    with cache_lock:
        if serial in layout_cache and (now - layout_cache[serial]["timestamp"]) < 5:
            return layout_cache[serial]["data"]

    output = run_cmd(f"android layout --device={serial} --pretty", timeout=8)
    try:
        data = json.loads(output)
        with cache_lock:
            layout_cache[serial] = {"timestamp": now, "data": data}
        return data
    except Exception as e:
        print(f"Error reading android layout for {serial}: {e}")
        return []

def parse_bounds(bounds_str):
    if not bounds_str:
        return None
    m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
    if m:
        return [int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))]
    return None

def parse_center(center_str):
    if not center_str:
        return None
    m = re.match(r'\[(\d+),(\d+)\]', center_str)
    if m:
        return [int(m.group(1)), int(m.group(2))]
    return None

def inspect_click_coordinate(serial, x_pct, y_pct):
    devices = get_connected_devices()
    dev = next((d for d in devices if d['serial'] == serial), None)
    if not dev:
        dev_w, dev_h, dev_dpi = 720, 1600, 420
    else:
        dev_w, dev_h, dev_dpi = dev['width'], dev['height'], dev['dpi']

    phys_x = int(x_pct * dev_w)
    phys_y = int(y_pct * dev_h)

    layout_nodes = get_device_layout(serial)
    if not layout_nodes:
        # Fallback if no layout tree
        return {
            "resource_id": "custom_clicked_element",
            "name": f"Clicked Element ({phys_x}px, {phys_y}px)",
            "view_class": "android.view.View",
            "parent_container_id": "Viewport Safe Area",
            "rel_x": round(x_pct, 4),
            "rel_y": round(y_pct, 4),
            "width_dp": 28,
            "height_dp": 28,
            "container_type": "body",
            "phys_x": phys_x,
            "phys_y": phys_y,
            "bounds": [phys_x-30, phys_y-30, phys_x+30, phys_y+30]
        }

    rv_node = next((n for n in layout_nodes if n.get('resource-id') == 'rvwB1gSignOnType'), None)
    rv_bounds = parse_bounds(rv_node.get('bounds')) if rv_node else [0, int(dev_h*0.25), dev_w, int(dev_h*0.85)]

    matching_nodes = []
    for node in layout_nodes:
        bounds = parse_bounds(node.get('bounds'))
        if not bounds:
            c = parse_center(node.get('center'))
            if c:
                bounds = [c[0]-35, c[1]-35, c[0]+35, c[1]+35]
        
        if bounds and bounds[0] <= phys_x <= bounds[2] and bounds[1] <= phys_y <= bounds[3]:
            area = (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
            matching_nodes.append((area, node, bounds))

    matching_nodes.sort(key=lambda item: item[0])

    if matching_nodes:
        smallest_area, target_node, bounds = matching_nodes[0]
        res_id = target_node.get('resource-id')
        if not res_id:
            res_id = f"node_{phys_x}_{phys_y}"

        view_class = target_node.get('class', 'android.view.View')
        center = parse_center(target_node.get('center')) or [(bounds[0]+bounds[2])//2, (bounds[1]+bounds[3])//2]

        # Build complete UI Hierarchy Chain from Root down to Selected Leaf Node
        hierarchy_chain = []
        for area, node, n_bounds in reversed(matching_nodes):
            n_id = node.get('resource-id') or node.get('class', 'View').split('.')[-1]
            n_cls = node.get('class', 'View')
            hierarchy_chain.append({
                "resource_id": n_id,
                "class": n_cls,
                "bounds": n_bounds
            })

        is_list_item = "account" in res_id.lower() or "rvw" in res_id.lower() or "list" in res_id.lower() or (rv_bounds and rv_bounds[0] <= phys_x <= rv_bounds[2] and rv_bounds[1] <= phys_y <= rv_bounds[3])

        if is_list_item and rv_bounds:
            parent_container = "rvwB1gSignOnType"
            rel_x = (center[0] - rv_bounds[0]) / float(rv_bounds[2] - rv_bounds[0])
            rel_y = (center[1] - rv_bounds[1]) / float(rv_bounds[3] - rv_bounds[1])
            container_type = "list"
        else:
            parent_container = "Header Bar" if phys_y < dev_h * 0.15 else "Viewport Safe Area"
            rel_x = center[0] / float(dev_w)
            rel_y = center[1] / float(dev_h)
            container_type = "header" if phys_y < dev_h * 0.15 else "body"

        w_px = bounds[2] - bounds[0]
        h_px = bounds[3] - bounds[1]
        w_dp = max(16, int(w_px / (dev_dpi / 160.0)))
        h_dp = max(16, int(h_px / (dev_dpi / 160.0)))

        name = res_id.replace('txtvw_', '').replace('imgvw_', '').replace('imageView', '')

        return {
            "resource_id": res_id,
            "name": name,
            "view_class": view_class,
            "parent_container_id": parent_container,
            "rel_x": round(rel_x, 4),
            "rel_y": round(rel_y, 4),
            "width_dp": w_dp,
            "height_dp": h_dp,
            "container_type": container_type,
            "phys_x": phys_x,
            "phys_y": phys_y,
            "bounds": bounds,
            "hierarchy_chain": hierarchy_chain,
            "bounds_pct": [
                round(bounds[0] / float(dev_w) * 100, 2),
                round(bounds[1] / float(dev_h) * 100, 2),
                round((bounds[2] - bounds[0]) / float(dev_w) * 100, 2),
                round((bounds[3] - bounds[1]) / float(dev_h) * 100, 2)
            ]
        }
    else:
        # Fallback click location
        return {
            "resource_id": f"clicked_point_{phys_x}_{phys_y}",
            "name": f"Clicked Point ({phys_x}px, {phys_y}px)",
            "view_class": "android.view.View",
            "parent_container_id": "Viewport Safe Area",
            "rel_x": round(x_pct, 4),
            "rel_y": round(y_pct, 4),
            "width_dp": 28,
            "height_dp": 28,
            "container_type": "body",
            "phys_x": phys_x,
            "phys_y": phys_y,
            "bounds": [phys_x-20, phys_y-20, phys_x+20, phys_y+20],
            "bounds_pct": [round((x_pct*100)-3, 2), round((y_pct*100)-2, 2), 6.0, 4.0]
        }

class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True

class LiveDeviceHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path_clean = path.split('?')[0].split('#')[0]
        if path_clean == "/":
            path_clean = "/index.html"
        return os.path.join(WORKSPACE_DIR, path_clean.lstrip('/'))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        
        if parsed.path == "/api/devices":
            devices = get_connected_devices()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(devices).encode('utf-8'))
            return
            
        elif parsed.path == "/api/screenshot":
            serial = params.get("serial", [""])[0]
            if serial:
                img_path = get_device_screenshot(serial)
            else:
                img_path = os.path.join(WORKSPACE_DIR, "screencap_default.png")

            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            
            if os.path.exists(img_path):
                with open(img_path, "rb") as f:
                    self.wfile.write(f.read())
            return

        elif parsed.path == "/api/layout":
            serial = params.get("serial", [""])[0]
            layout_data = get_device_layout(serial) if serial else []
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(layout_data).encode('utf-8'))
            return

        elif parsed.path == "/api/inspect_click":
            serial = params.get("serial", [""])[0]
            x_pct = float(params.get("x_pct", ["0"])[0])
            y_pct = float(params.get("y_pct", ["0"])[0])
            
            result = inspect_click_coordinate(serial, x_pct, y_pct)
            
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode('utf-8'))
            return

        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/save_golden":
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            payload = json.loads(post_data.decode('utf-8'))
            
            golden_path = os.path.join(WORKSPACE_DIR, "golden_signatures.json")
            existing = {}
            if os.path.exists(golden_path):
                try:
                    with open(golden_path, "r", encoding="utf-8") as f:
                        existing = json.load(f)
                except Exception:
                    existing = {}
                    
            res_id = payload.get("resource_id", "custom_element")
            existing[res_id] = payload
            
            with open(golden_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2)
                
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "saved_key": res_id}).encode('utf-8'))
            return

if __name__ == "__main__":
    print(f"Starting Multithreaded ADB Hit-Test Server on http://localhost:{PORT}")
    server = ThreadedHTTPServer(("", PORT), LiveDeviceHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
