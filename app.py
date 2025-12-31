import os
import json
import threading
import time
from datetime import datetime
from io import BytesIO
from urllib.parse import urlparse
import requests
from PIL import Image
from flask import Flask, render_template_string, jsonify, send_from_directory
import tkinter as tk
from tkinter import simpledialog, messagebox, ttk

# Directories
os.makedirs("./logos", exist_ok=True)
os.makedirs("./static", exist_ok=True)

# Default static image
DEFAULT_IMAGE = "./static/default.png"

# Create a simple placeholder if it doesn't exist
if not os.path.exists(DEFAULT_IMAGE):
    placeholder = Image.new('RGBA', (196, 196), (220, 220, 220, 255))
    placeholder.save(DEFAULT_IMAGE)

# JSON file
SITES_FILE = "./sites.json"

# Load or initialize sites
if os.path.exists(SITES_FILE):
    with open(SITES_FILE, "r") as f:
        sites = json.load(f)
else:
    sites = {}

# Flask app
app = Flask(__name__)
lock = threading.Lock()

def fetch_favicon(url):
    parsed = urlparse(url)
    domain_key = parsed.netloc.replace(':', '_')
    filename = f"./logos/{domain_key}.png"
    if os.path.exists(filename):
        return filename

    base = f"{parsed.scheme}://{parsed.netloc}"
    for path in ["/favicon.ico", "/favicon.png", "/apple-touch-icon.png"]:
        try:
            full_url = base + path
            r = requests.get(full_url, timeout=5)
            if r.status_code == 200 and 'image' in r.headers.get('content-type', ''):
                image = Image.open(BytesIO(r.content)).convert("RGBA")
                image = image.resize((196, 196), Image.LANCZOS)
                image.save(filename)
                return filename
        except Exception:
            continue
    return DEFAULT_IMAGE

def check_website(site_info):
    url = site_info["url"]
    expected_element = site_info["element"]
    ports = site_info.get("ports", [80, 443])
    allow_refused = site_info.get("allow_refused", False)
    allow_no_response = site_info.get("allow_no_response", False)
    allow_ip_error = site_info.get("allow_ip_error", False)

    for port in ports:
        parsed = urlparse(url)
        scheme = "https" if port == 443 else "http"
        host = parsed.hostname or parsed.netloc.split(':')[0]
        target_url = f"{scheme}://{host}:{port}{parsed.path}"

        try:
            r = requests.get(target_url, timeout=10)
            if r.status_code != 200 or expected_element not in r.text:
                return "down"
        except requests.exceptions.ConnectionError as e:
            if "refused" in str(e).lower() and not allow_refused:
                return "down"
            # Other connection errors (e.g. host down) treated like refused
            if not allow_refused:
                return "down"
        except requests.exceptions.Timeout:
            if not allow_no_response:
                return "down"
        except requests.exceptions.RequestException as e:
            # DNS failure, name resolution, etc.
            if "name" in str(e).lower() or "not known" in str(e).lower() or not allow_ip_error:
                return "down"
        # If we get here for any port, assume up
    return "up"

def monitor_websites():
    while True:
        with lock:
            now = datetime.now().isoformat()
            for domain, info in list(sites.items()):
                status = check_website(info)
                info.setdefault("history", []).append({"time": now, "status": status})
                if len(info["history"]) > 100:
                    info["history"] = info["history"][-100:]
                info["current_status"] = status
                if status == "down":
                    info["last_down"] = now
            with open(SITES_FILE, "w") as f:
                json.dump(sites, f, indent=4)
        time.sleep(600)  # Check every 10 minutes

@app.route("/")
def index():
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Website Status Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body {
            background: #f0f4f8;
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 20px;
            color: #333;
        }
        h1 {
            text-align: center;
            color: #2c3e50;
            margin-bottom: 30px;
        }
        #dashboard {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
            gap: 20px;
            max-width: 1200px;
            margin: 0 auto;
        }
        .site {
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
            transition: transform 0.2s;
        }
        .site:hover {
            transform: translateY(-5px);
        }
        .status-header {
            display: flex;
            align-items: center;
            margin-bottom: 15px;
        }
        .status-dot {
            width: 20px;
            height: 20px;
            border-radius: 50%;
            margin-right: 10px;
        }
        .online { background: #27ae60; }
        .offline { background: #e74c3c; }
        h2 {
            margin: 0;
            font-size: 1.2em;
            color: #34495e;
        }
        .status-text {
            font-weight: bold;
            margin-left: 10px;
        }
        img {
            display: block;
            margin: 0 auto 15px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }
        .info {
            font-size: 0.9em;
            color: #7f8c8d;
            margin-bottom: 15px;
        }
        canvas {
            background: #f9fbfc;
            border-radius: 8px;
            padding: 10px;
        }
    </style>
</head>
<body>
    <h1>Website Status Dashboard</h1>
    <div id="dashboard"></div>

    <script>
    async function updateDashboard() {
        try {
            const resp = await fetch('/status.json');
            const data = await resp.json();
            const container = document.getElementById('dashboard');
            container.innerHTML = '';

            Object.keys(data).forEach(domain => {
                const site = data[domain];
                const safeId = domain.replace(/\\./g, '_').replace(/:/g, '_');
                const statusClass = site.current_status === 'up' ? 'online' : 'offline';
                const statusText = site.current_status === 'up' ? 'Online' : 'Offline';
                const lastDown = site.last_down ? new Date(site.last_down).toLocaleString() : 'Never';

                const div = document.createElement('div');
                div.className = 'site';
                div.innerHTML = `
                    <div class="status-header">
                        <span class="status-dot ${statusClass}"></span>
                        <h2>${domain}</h2>
                        <span class="status-text">${statusText}</span>
                    </div>
                    <img src="${site.logo || '/static/default.png'}" width="196" height="196" alt="${domain} logo">
                    <div class="info"><strong>Last Down:</strong> ${lastDown}</div>
                    <canvas id="chart_${safeId}" height="150"></canvas>
                `;
                container.appendChild(div);

                const ctx = document.getElementById('chart_' + safeId).getContext('2d');
                const labels = site.history.map(h => new Date(h.time).toLocaleString());
                const values = site.history.map(h => h.status === 'up' ? 1 : 0);

                new Chart(ctx, {
                    type: 'line',
                    data: {
                        labels,
                        datasets: [{
                            label: 'Uptime (1=Up, 0=Down)',
                            data: values,
                            borderColor: '#3498db',
                            backgroundColor: 'rgba(52, 152, 219, 0.2)',
                            fill: true,
                            tension: 0.3
                        }]
                    },
                    options: {
                        animation: false,
                        plugins: { legend: { display: true, position: 'top' } },
                        scales: {
                            y: { min: 0, max: 1, ticks: { stepSize: 1 } }
                        }
                    }
                });
            });
        } catch (err) {
            console.error(err);
        }
    }
    updateDashboard();
    setInterval(updateDashboard, 10000);
    </script>
</body>
</html>
""")

@app.route("/status.json")
def status_json():
    with lock:
        return jsonify(sites)

@app.route("/logos/<path:path>")
def send_logo(path):
    return send_from_directory("./logos", path)

@app.route("/static/<path:path>")
def send_static(path):
    return send_from_directory("./static", path)

def run_flask():
    app.run(port=5000, debug=False, use_reloader=False)

def manage_sites_gui():
    root = tk.Tk()
    root.title("Website Status Manager")
    root.geometry("900x600")

    def refresh_list():
        for item in tree.get_children():
            tree.delete(item)
        with lock:
            for domain in sites:
                info = sites[domain]
                last_down_raw = info.get("last_down")
                if last_down_raw is None or last_down_raw == "Never":
                    last_down_display = "Never"
                else:
                    try:
                        # Handle ISO format string
                        dt = datetime.fromisoformat(last_down_raw)
                        last_down_display = dt.strftime("%Y-%m-%d %H:%M")
                    except (ValueError, TypeError):
                        last_down_display = "Unknown"
                tree.insert("", "end", values=(domain, info["element"], last_down_display))

    def add_site():
        url = simpledialog.askstring("Add Site", "Enter full URL (e.g. https://example.com):")
        if not url or not url.startswith(("http://", "https://")):
            messagebox.showerror("Error", "Invalid URL")
            return
        element = simpledialog.askstring("Expected Content", "Text/string that appears when site is UP (from HTML source):")
        if not element:
            return

        mark_down_refused = messagebox.askyesno("Detection", "Mark as DOWN if connection refused? (Yes = detect as down)")
        mark_down_timeout = messagebox.askyesno("Detection", "Mark as DOWN on timeout/no response? (Yes = detect as down)")
        mark_down_dns = messagebox.askyesno("Detection", "Mark as DOWN on DNS/IP error? (Yes = detect as down)")

        logo = fetch_favicon(url)
        with lock:
            sites[url] = {
                "url": url,
                "element": element,
                "allow_refused": not mark_down_refused,
                "allow_no_response": not mark_down_timeout,
                "allow_ip_error": not mark_down_dns,
                "logo": logo,
                "ports": [80, 443],
                "history": [],
                "current_status": "up",
                "last_down": None
            }
            json.dump(sites, open(SITES_FILE, "w"), indent=4)
        refresh_list()

    def edit_site():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select a site first")
            return
        domain = tree.item(sel[0])["values"][0]
        with lock:
            site = sites[domain]

        new_elem = simpledialog.askstring("Edit", "Expected element/text (from HTML source):", initialvalue=site["element"])
        if new_elem is not None and new_elem != "":
            site["element"] = new_elem

        mark_down_refused = messagebox.askyesno("Detection", "Mark as DOWN if connection refused?")
        mark_down_timeout = messagebox.askyesno("Detection", "Mark as DOWN on timeout?")
        mark_down_dns = messagebox.askyesno("Detection", "Mark as DOWN on DNS error?")

        with lock:
            site["allow_refused"] = not mark_down_refused
            site["allow_no_response"] = not mark_down_timeout
            site["allow_ip_error"] = not mark_down_dns
            json.dump(sites, open(SITES_FILE, "w"), indent=4)
        refresh_list()

    def delete_site():
        sel = tree.selection()
        if not sel:
            return
        domain = tree.item(sel[0])["values"][0]
        if messagebox.askyesno("Delete", f"Delete {domain}?"):
            with lock:
                logo = sites[domain].get("logo", "")
                del sites[domain]
                json.dump(sites, open(SITES_FILE, "w"), indent=4)
                if logo and logo.startswith("./logos/") and os.path.exists(logo):
                    try: os.remove(logo)
                    except: pass
            refresh_list()

    tree = ttk.Treeview(root, columns=("URL", "Element", "Last Down"), show="headings")
    tree.heading("URL", text="URL")
    tree.heading("Element", text="Expected Element")
    tree.heading("Last Down", text="Last Down")
    tree.column("URL", width=400)
    tree.pack(fill="both", expand=True)

    btns = tk.Frame(root)
    btns.pack(pady=10)
    tk.Button(btns, text="Add", command=add_site).pack(side="left", padx=5)
    tk.Button(btns, text="Edit", command=edit_site).pack(side="left", padx=5)
    tk.Button(btns, text="Delete", command=delete_site).pack(side="left", padx=5)
    tk.Button(btns, text="Refresh", command=refresh_list).pack(side="left", padx=5)

    refresh_list()
    root.mainloop()

# Cleanup old "Never" values to standardize to None
with lock:
    for info in sites.values():
        if info.get("last_down") == "Never":
            info["last_down"] = None
    with open(SITES_FILE, "w") as f:
        json.dump(sites, f, indent=4)

if __name__ == "__main__":
    threading.Thread(target=monitor_websites, daemon=True).start()
    threading.Thread(target=run_flask, daemon=True).start()
    manage_sites_gui()