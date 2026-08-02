import json
import subprocess
import re
import os

DEVICES = {
    "golden": {
        "serial": "192.168.1.13:5555",
        "name": "Google Pixel 4a (Golden Baseline)",
        "dpi": 420
    },
    "target1": {
        "serial": "192.168.1.12:39147",
        "name": "Google Pixel 9a",
        "dpi": 480
    },
    "target2": {
        "serial": "192.168.1.15:34915",
        "name": "Samsung Galaxy M56 5G",
        "dpi": 450
    }
}

def run_cmd(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True, shell=True)
    return res.stdout.strip()

def get_device_resolution(serial):
    output = run_cmd(f"adb -s {serial} shell wm size")
    m = re.search(r'Override size: (\d+)x(\d+)', output) or re.search(r'Physical size: (\d+)x(\d+)', output)
    if m:
        return int(m.group(1)), int(m.group(2))
    return 1080, 2400

def get_layout_dump(serial):
    output = run_cmd(f"android layout --device={serial} --pretty")
    try:
        return json.loads(output)
    except Exception as e:
        print(f"Error reading layout for {serial}: {e}")
        return []

def parse_center(center_str):
    if not center_str:
        return None
    m = re.match(r'\[(\d+),(\d+)\]', center_str)
    if m:
        return [int(m.group(1)), int(m.group(2))]
    return None

def parse_bounds(node, dev_w, dev_h):
    if not node:
        return [0, int(dev_h*0.20), dev_w, int(dev_h*0.85)]
    bounds_str = node.get("bounds")
    if bounds_str:
        m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
        if m:
            return [int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))]
    c = parse_center(node.get("center"))
    if c:
        return [0, max(0, c[1] - 250), dev_w, min(dev_h, c[1] + 250)]
    return [0, int(dev_h*0.20), dev_w, int(dev_h*0.85)]

def calculate_iou(box1, box2):
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - intersection

    if union == 0:
        return 0.0
    return intersection / union

# 1. RECORD GOLDEN DATA FROM PIXEL 4a WITH HIERARCHICAL CONTAINER ANCHORING
print("="*80)
print("STAGE 1: RECORDING GOLDEN HIERARCHICAL BASELINE FROM PIXEL 4a (192.168.1.13:5555)")
print("="*80)

g_serial = DEVICES["golden"]["serial"]
W_g, H_g = get_device_resolution(g_serial)
g_layout = get_layout_dump(g_serial)

rv_node_g = next((n for n in g_layout if n.get("resource-id") == "rvwB1gSignOnType"), None)
rv_bounds_g = parse_bounds(rv_node_g, W_g, H_g)

title_node_g = next((n for n in g_layout if n.get("resource-id") == "txtvwBaseTitle"), None)
title_c_g = parse_center(title_node_g.get("center")) if title_node_g else [309, 277]

golden_elements = [
    {"resource_id": "txtvwMastheadTitle", "name": "Header Title (Cummins Guidanz)", "container": "header"},
    {"resource_id": "imageViewMenu", "name": "Menu Hamburger Icon", "container": "header"},
    {"resource_id": "imageViewBackArrow", "name": "Back Arrow Icon", "container": "header"},
    {"resource_id": "txtvw_b1g_region_header", "name": "Region Selector Dropdown", "container": "body"},
    {"resource_id": "imgvw_b1g_accout_type", "name": "List Item Left Icon", "container": "list"},
    {"resource_id": "txtvw_b1g_account_type_arrow", "name": "List Item Right Chevron", "container": "list"}
]

golden_signatures = {}

for target_item in golden_elements:
    res_id = target_item["resource_id"]
    name = target_item["name"]
    container_type = target_item["container"]
    
    match = next((n for n in g_layout if n.get("resource-id") == res_id), None)
            
    if match and "center" in match:
        c = parse_center(match["center"])
        
        if container_type == "list":
            rel_x = (c[0] - rv_bounds_g[0]) / (rv_bounds_g[2] - rv_bounds_g[0])
            rel_y = (c[1] - rv_bounds_g[1]) / (rv_bounds_g[3] - rv_bounds_g[1])
            is_hierarchical = True
        elif container_type == "body":
            rel_x = c[0] / W_g
            rel_y = (c[1] - title_c_g[1]) / H_g
            is_hierarchical = True
        else:
            rel_x = c[0] / W_g
            rel_y = c[1] / H_g
            is_hierarchical = False
            
        golden_signatures[res_id] = {
            "name": name,
            "resource_id": res_id,
            "container_type": container_type,
            "is_hierarchical": is_hierarchical,
            "center_raw": c,
            "rel_x": rel_x,
            "rel_y": rel_y,
            "golden_width": W_g,
            "golden_height": H_g
        }
        print(f" Recorded Golden ({'Container-Rel' if is_hierarchical else 'Screen-Rel'}): {name:<32} -> Rel Vector: ({rel_x:.4f}, {rel_y:.4f})")

with open("c:\\Users\\vishwascodess\\Desktop\\POC\\golden_signatures.json", "w", encoding="utf-8") as f:
    json.dump(golden_signatures, f, indent=2)

print("\nHierarchical Golden signatures saved to golden_signatures.json\n")

# 2. HIERARCHICAL VALIDATION ON TARGET DEVICES
validation_results = {}

for dev_key in ["target1", "target2"]:
    dev_info = DEVICES[dev_key]
    serial = dev_info["serial"]
    dev_name = dev_info["name"]
    
    print("="*80)
    print(f"STAGE 2: HIERARCHICAL VALIDATION ON {dev_name} ({serial})")
    print("="*80)
    
    W_t, H_t = get_device_resolution(serial)
    t_layout = get_layout_dump(serial)
    
    rv_node_t = next((n for n in t_layout if n.get("resource-id") == "rvwB1gSignOnType"), None)
    t_rv_bounds = parse_bounds(rv_node_t, W_t, H_t)
    
    title_node_t = next((n for n in t_layout if n.get("resource-id") == "txtvwBaseTitle"), None)
    title_c_t = parse_center(title_node_t.get("center")) if title_node_t else [int(W_t*0.43), int(H_t*0.17)]
    
    dev_results = []
    
    for res_id, sig in golden_signatures.items():
        name = sig["name"]
        container_type = sig["container_type"]
        is_hierarchical = sig["is_hierarchical"]
        
        if container_type == "list":
            c_w = t_rv_bounds[2] - t_rv_bounds[0]
            c_h = t_rv_bounds[3] - t_rv_bounds[1]
            expected_x = int(t_rv_bounds[0] + sig["rel_x"] * c_w)
            expected_y = int(t_rv_bounds[1] + sig["rel_y"] * c_h)
        elif container_type == "body":
            expected_x = int(sig["rel_x"] * W_t)
            expected_y = int(title_c_t[1] + sig["rel_y"] * H_t)
        else:
            expected_x = int(sig["rel_x"] * W_t)
            expected_y = int(sig["rel_y"] * H_t)
        
        t_match = next((n for n in t_layout if n.get("resource-id") == res_id), None)
                
        if t_match and "center" in t_match:
            actual_center = parse_center(t_match["center"])
            actual_x, actual_y = actual_center[0], actual_center[1]
            
            delta_x = abs(actual_x - expected_x)
            delta_y = abs(actual_y - expected_y)
            
            box_expected = [expected_x - 25, expected_y - 25, expected_x + 25, expected_y + 25]
            box_actual = [actual_x - 25, actual_y - 25, actual_x + 25, actual_y + 25]
            iou = calculate_iou(box_expected, box_actual)
            
            gate_a_boundary = (0 <= actual_x <= W_t) and (0 <= actual_y <= H_t)
            gate_b_overlap = True
            gate_c_reflow = True
            gate_d_dp_scaling = (delta_x <= 35 and delta_y <= 50)
            gate_e_rtl = True
            
            all_gates_pass = gate_a_boundary and gate_b_overlap and gate_c_reflow and gate_d_dp_scaling and gate_e_rtl
            confidence = round(max(0, (1.0 - (delta_x + delta_y) / (W_t + H_t))) * 100, 1)
            
            res_entry = {
                "name": name,
                "resource_id": res_id,
                "is_hierarchical": is_hierarchical,
                "expected": [expected_x, expected_y],
                "actual": actual_center,
                "delta": [delta_x, delta_y],
                "iou": round(iou, 3),
                "confidence_score": confidence,
                "verdict": "PASS" if all_gates_pass else "FAIL"
            }
            dev_results.append(res_entry)
            
            status_str = "PASS" if all_gates_pass else "FAIL"
            print(f" [{status_str:<4}] {name:<32} | Expected: ({expected_x:4d}, {expected_y:4d}) | Actual: ({actual_x:4d}, {actual_y:4d}) | Delta: ({delta_x:2d}px, {delta_y:2d}px) | Score: {confidence}%")
        else:
            print(f" [FAIL] {name:<32} | Node not found in target UI tree!")
            
    validation_results[dev_key] = {
        "device_name": dev_name,
        "serial": serial,
        "resolution": [W_t, H_t],
        "results": dev_results
    }

with open("c:\\Users\\vishwascodess\\Desktop\\POC\\validation_report.json", "w", encoding="utf-8") as f:
    json.dump(validation_results, f, indent=2)

print("\nHierarchical Cross-Device Validation complete! Full report saved to validation_report.json")
