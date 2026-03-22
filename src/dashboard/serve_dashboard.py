"""
serve_dashboard.py
==================
A premium, dark-mode dashboard to visualize the T1D Database and provide
an Operator Control Panel to trigger live events using the VirtualPatientModel.
"""

import http.server
import socketserver
import sqlite3
import json
import os
import sys
from urllib.parse import urlparse, parse_qs
from datetime import datetime

# Configuration
PORT = 8000
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "t1d_study_database.db"))
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from src.simulation.patient_model import VirtualPatientModel
except ImportError:
    VirtualPatientModel = None

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Adaptive Control System Monitor</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #0b0f19;
            --surface-color: rgba(22, 28, 45, 0.6);
            --surface-border: rgba(255, 255, 255, 0.05);
            --primary: #10b981; 
            --accent: #3b82f6; 
            --danger: #ef4444; 
            --warning: #f59e0b; 
            --text-main: #f8fafc;
            --text-dim: #94a3b8;
            --font-family: 'Outfit', sans-serif;
        }

        body {
            font-family: var(--font-family);
            background: var(--bg-color);
            background-image: radial-gradient(circle at top left, rgba(59, 130, 246, 0.1), transparent 40%),
                              radial-gradient(circle at bottom right, rgba(16, 185, 129, 0.05), transparent 40%);
            color: var(--text-main);
            margin: 0;
            padding: 0;
            min-height: 100vh;
            display: flex;
            justify-content: center;
        }

        .container {
            max-width: 1200px;
            width: 100%;
            padding: 2.5rem;
        }

        header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 2.5rem;
        }

        .logo-area h1 {
            font-size: 2rem;
            font-weight: 600;
            margin: 0;
            background: linear-gradient(135deg, #f8fafc, #94a3b8);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .logo-area .subtitle {
            font-size: 1rem;
            color: var(--accent);
            font-weight: 500;
            letter-spacing: 0.5px;
            margin-top: 0.2rem;
        }

        .system-status {
            display: flex;
            align-items: center;
            gap: 12px;
            background: var(--surface-color);
            backdrop-filter: blur(12px);
            border: 1px solid var(--surface-border);
            padding: 10px 20px;
            border-radius: 50px;
            font-size: 0.95rem;
            font-weight: 500;
            box-shadow: 0 4px 20px rgba(0,0,0,0.2);
        }

        .status-dot {
            width: 10px;
            height: 10px;
            background-color: var(--primary);
            border-radius: 50%;
            box-shadow: 0 0 10px var(--primary);
            animation: pulse 2s infinite;
        }

        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7); }
            70% { box-shadow: 0 0 0 10px rgba(16, 185, 129, 0); }
            100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
        }

        .profile-selector {
            margin-bottom: 2rem;
            text-align: right;
        }

        .profile-selector select {
            background: var(--surface-color);
            color: var(--text-main);
            border: 1px solid var(--surface-border);
            padding: 10px 16px;
            border-radius: 12px;
            font-family: var(--font-family);
            font-size: 1rem;
            cursor: pointer;
            backdrop-filter: blur(10px);
            outline: none;
        }

        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2.5rem;
        }

        .card {
            background: var(--surface-color);
            backdrop-filter: blur(16px);
            border: 1px solid var(--surface-border);
            border-radius: 24px;
            padding: 1.8rem;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.15);
        }

        .metric-label {
            color: var(--text-dim);
            font-size: 0.95rem;
            font-weight: 500;
            margin-bottom: 0.5rem;
        }

        .metric-value {
            font-size: 2.8rem;
            font-weight: 600;
            color: var(--text-main);
            display: flex;
            align-items: baseline;
            gap: 8px;
        }

        .metric-unit {
            font-size: 1rem;
            color: var(--text-dim);
            font-weight: 400;
        }

        .chart-card {
            grid-column: 1 / -1;
            padding: 2rem;
        }

        .chart-container {
            position: relative;
            height: 350px;
            width: 100%;
        }

        /* Operator Control Panel */
        .control-panel {
            display: flex;
            flex-wrap: wrap;
            gap: 1.5rem;
            align-items: center;
        }

        .input-group {
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }

        .input-group label {
            font-size: 0.9rem;
            color: var(--text-dim);
        }

        .input-group input {
            background: rgba(0,0,0,0.2);
            border: 1px solid var(--surface-border);
            color: var(--text-main);
            padding: 10px 16px;
            border-radius: 12px;
            font-family: var(--font-family);
            font-size: 1rem;
            width: 120px;
            outline: none;
        }

        .input-group input:focus {
            border-color: var(--accent);
        }

        .btn-trigger {
            background: linear-gradient(135deg, var(--accent), #2563eb);
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 12px;
            font-family: var(--font-family);
            font-size: 1rem;
            font-weight: 600;
            cursor: pointer;
            margin-top: auto;
            transition: transform 0.2s, box-shadow 0.2s;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .btn-trigger:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(59, 130, 246, 0.4);
        }
        
        .btn-trigger:disabled {
            opacity: 0.5;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }

        .event-log {
            margin-top: 1.5rem;
            font-size: 0.9rem;
            color: var(--text-dim);
            border-top: 1px solid var(--surface-border);
            padding-top: 1rem;
            max-height: 150px;
            overflow-y: auto;
        }
        
        .log-entry {
            margin-bottom: 0.5rem;
            padding-left: 1rem;
            border-left: 2px solid var(--accent);
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="logo-area">
                <h1>Closed-Loop Control Monitor</h1>
                <div class="subtitle">Operator Dashboard</div>
            </div>
            <div class="system-status">
                <div class="status-dot"></div>
                System Monitoring Active
            </div>
        </header>

        <div class="profile-selector">
            <select id="patient-select" onchange="loadPatientData(this.value)">
                <option value="">Loading profiles...</option>
            </select>
        </div>

        <div class="grid">
            <div class="card">
                <div class="metric-label">Current Glucose</div>
                <div class="metric-value">
                    <span id="current-glucose">--</span>
                    <span class="metric-unit">mg/dL</span>
                </div>
            </div>

            <div class="card">
                <div class="metric-label">Time in Range (TIR)</div>
                <div class="metric-value">
                    <span id="time-in-range">--</span>
                    <span class="metric-unit">%</span>
                </div>
            </div>

            <div class="card">
                <div class="metric-label">Safety Status</div>
                <div class="metric-value" style="font-size: 1.8rem; margin-top: 10px;">
                    <span id="safety-status" style="color: var(--primary)">Stable</span>
                </div>
            </div>
        </div>
        
        <!-- Operator Control Panel -->
        <div class="card" style="margin-bottom: 2.5rem;">
            <h3 style="margin: 0 0 1rem 0; font-size: 1.2rem; font-weight: 500;">Operator Controls: Live Simulation Trigger</h3>
            <p style="color: var(--text-dim); margin-bottom: 1.5rem; font-size: 0.95rem;">
                Enter parameters to trigger a live event on the active mathematical model. The system will simulate the physiological response over the next 4 hours and append it to the monitored trajectory.
            </p>
            <div class="control-panel">
                <div class="input-group">
                    <label>Meal Intake (Carbs g)</label>
                    <input type="number" id="input-carbs" value="45" min="0">
                </div>
                <div class="input-group">
                    <label>Manual Bolus (Units)</label>
                    <input type="number" id="input-bolus" value="0" min="0" step="0.5">
                </div>
                <button class="btn-trigger" id="btn-simulate" onclick="triggerSimulation()">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12l5 5L20 7"></path></svg>
                    Inject & Monitor Response
                </button>
            </div>
            <div class="event-log" id="event-log">
                <div class="log-entry">Operator initialized dashboard and loaded historical profile data.</div>
            </div>
        </div>

        <div class="card chart-card">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
                <h3 style="margin: 0; font-size: 1.2rem; font-weight: 500;">Continuous Glucose Dynamics</h3>
            </div>
            <div class="chart-container">
                <canvas id="glucoseChart"></canvas>
            </div>
        </div>

    </div>

    <script>
        let chartInstance = null;
        let currentChartLabels = [];
        let currentChartData = [];
        let lastTimestamp = 0;
        
        Chart.defaults.color = '#94a3b8';
        Chart.defaults.font.family = "'Outfit', sans-serif";

        async function init() {
            try {
                const res = await fetch('/api/stats');
                const stats = await res.json();
                
                const select = document.getElementById('patient-select');
                select.innerHTML = '';
                stats.patients.list.forEach(p => {
                    const opt = document.createElement('option');
                    opt.value = p.id;
                    opt.text = `Patient Profile: ${p.label}`;
                    select.appendChild(opt);
                });

                if (stats.patients.list.length > 0) {
                    select.value = stats.patients.list[0].id;
                    loadPatientData(stats.patients.list[0].id);
                }
            } catch (e) {
                console.error("Dashboard load failed", e);
            }
        }

        async function loadPatientData(patientId) {
            if (!patientId) return;
            try {
                const res = await fetch(`/api/patient_data?id=${patientId}`);
                const data = await res.json();
                
                const readings = data.cgm;
                if (!readings || readings.length === 0) return;

                const step = Math.max(1, Math.floor(readings.length / 200));
                const sampled = readings.filter((_, i) => i % step === 0);

                currentChartLabels = sampled.map(d => {
                    lastTimestamp = new Date(d.t).getTime();
                    return new Date(d.t);
                });
                currentChartData = sampled.map(d => Math.round(d.v));
                
                updateMetrics();
                renderChart();
                logEvent(`Loaded historical data for patient ${patientId.substring(0,8)}. Ready for live inputs.`);
            } catch (e) {
                console.error("Failed to load patient data", e);
            }
        }
        
        function updateMetrics() {
            if (currentChartData.length === 0) return;
            
            const currentGlucose = currentChartData[currentChartData.length - 1];
            document.getElementById('current-glucose').innerText = currentGlucose;
            
            let inRange = 0;
            let belowRange = 0;
            let aboveRange = 0;
            
            currentChartData.forEach(v => {
                if (v < 70) belowRange++;
                else if (v > 180) aboveRange++;
                else inRange++;
            });
            
            const total = currentChartData.length;
            const tir = ((inRange / total) * 100).toFixed(1);
            const tbr = ((belowRange / total) * 100).toFixed(1);

            document.getElementById('time-in-range').innerText = tir;

            const safetyEl = document.getElementById('safety-status');
            if (currentGlucose < 70) {
                safetyEl.innerText = "Hypoglycaemia Risk";
                safetyEl.style.color = "var(--danger)";
            } else if (currentGlucose > 180) {
                safetyEl.innerText = "Hyperglycaemia";
                safetyEl.style.color = "var(--warning)";
            } else {
                safetyEl.innerText = tbr > 4 ? "Review Hypo Risk" : "Stable";
                safetyEl.style.color = tbr > 4 ? "var(--warning)" : "var(--primary)";
            }
        }

        function renderChart() {
            const ctx = document.getElementById('glucoseChart').getContext('2d');
            
            if (chartInstance) {
                chartInstance.destroy();
            }

            const formatLabels = currentChartLabels.map(d => {
                return `${d.getHours()}:${d.getMinutes().toString().padStart(2, '0')}`;
            });
            
            const gradient = ctx.createLinearGradient(0, 0, 0, 350);
            gradient.addColorStop(0, 'rgba(16, 185, 129, 0.4)');
            gradient.addColorStop(1, 'rgba(16, 185, 129, 0.0)');

            chartInstance = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: formatLabels,
                    datasets: [{
                        label: 'Glucose (mg/dL)',
                        data: currentChartData,
                        borderColor: '#10b981',
                        backgroundColor: gradient,
                        borderWidth: 3,
                        tension: 0.4,
                        pointRadius: 0,
                        pointHoverRadius: 6,
                        fill: true
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: { duration: 800 },
                    interaction: { mode: 'index', intersect: false },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            backgroundColor: 'rgba(15, 23, 42, 0.9)',
                            titleColor: '#fff',
                            bodyColor: '#10b981',
                            callbacks: {
                                label: function(context) { return context.parsed.y + ' mg/dL'; }
                            }
                        }
                    },
                    scales: {
                        y: {
                            suggestedMin: 40,
                            suggestedMax: 250,
                            grid: { color: 'rgba(255,255,255,0.03)' },
                            ticks: {
                                callback: function(value) {
                                    if (value === 70 || value === 180) return value + ' ★';
                                    return value;
                                }
                            }
                        },
                        x: {
                            grid: { display: false },
                            ticks: { maxTicksLimit: 8 }
                        }
                    }
                },
                plugins: [{
                    id: 'targetRangeZone',
                    beforeDraw(chart) {
                        const {ctx, chartArea: {top, right, bottom, left, width, height}, scales: {x, y}} = chart;
                        ctx.save();
                        const y180 = y.getPixelForValue(180);
                        const y70 = y.getPixelForValue(70);
                        const boundedY180 = Math.max(top, y180);
                        const boundedY70 = Math.min(bottom, y70);
                        if(boundedY70 > boundedY180) {
                            ctx.fillStyle = 'rgba(255, 255, 255, 0.02)';
                            ctx.fillRect(left, boundedY180, width, boundedY70 - boundedY180);
                        }
                        ctx.restore();
                    }
                }]
            });
        }
        
        function logEvent(msg) {
            const logPanel = document.getElementById('event-log');
            const entry = document.createElement('div');
            entry.className = 'log-entry';
            const timeStr = new Date().toLocaleTimeString();
            entry.innerText = `[${timeStr}] ${msg}`;
            logPanel.prepend(entry);
        }

        async function triggerSimulation() {
            const carbs = document.getElementById('input-carbs').value;
            const bolus = document.getElementById('input-bolus').value;
            const btn = document.getElementById('btn-simulate');
            
            btn.disabled = true;
            btn.innerHTML = 'Simulating...';
            logEvent(`Operator triggered live simulation: Meal = ${carbs}g Carbs, Bolus = ${bolus}U.`);
            
            try {
                const res = await fetch(`/api/simulate_event?carbs=${carbs}&bolus=${bolus}`);
                const data = await res.json();
                
                if (data.error) {
                    logEvent(`Simulation Error: ${data.error}`);
                } else {
                    const simPoints = data.cgm;
                    
                    // Increment timestamps naturally from the last recorded point
                    let nextTime = lastTimestamp;
                    
                    simPoints.forEach(val => {
                        nextTime += 5 * 60 * 1000; // 5 mins in ms
                        currentChartLabels.push(new Date(nextTime));
                        currentChartData.push(Math.round(val));
                    });
                    
                    lastTimestamp = nextTime;
                    
                    // Keep the chart from getting too crowded by removing old points
                    const maxPoints = 300;
                    if (currentChartData.length > maxPoints) {
                        currentChartData = currentChartData.slice(currentChartData.length - maxPoints);
                        currentChartLabels = currentChartLabels.slice(currentChartLabels.length - maxPoints);
                    }
                    
                    updateMetrics();
                    renderChart();
                    logEvent(`Model simulation complete. 4 hours of forward simulation appended to monitor.`);
                }
            } catch (e) {
                console.error(e);
                logEvent(`Failed to fetch simulation from server.`);
            }
            
            btn.disabled = false;
            btn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12l5 5L20 7"></path></svg> Inject & Monitor Response';
        }

        init();
    </script>
</body>
</html>
"""

class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        
        if parsed.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode('utf-8'))
            return

        if parsed.path == '/api/stats':
            self.handle_api_stats()
            return
            
        if parsed.path == '/api/patient_data':
            query = parse_qs(parsed.query)
            pid = query.get('id', [None])[0]
            self.handle_api_patient_data(pid)
            return
            
        if parsed.path == '/api/simulate_event':
            query = parse_qs(parsed.query)
            carbs = float(query.get('carbs', [0])[0])
            bolus = float(query.get('bolus', [0])[0])
            self.handle_api_simulate_event(carbs, bolus)
            return

        self.send_error(404, "Not Found")

    def handle_api_simulate_event(self, carbs_g, bolus_u):
        if not VirtualPatientModel:
            self.send_json({"error": "Simulation model not available in backend."})
            return
            
        try:
            # Default adult parameters
            params = {
                "body_weight_kg": 75.0,
                "insulin_sensitivity": 50.0,
                "carb_ratio": 15.0,
                "basal_rate": 1.0,
                "target_glucose": 110,
                "p1": 0.028,
                "p2": 0.025,
                "p3": 0.000013,
                "tau_sc": 55.0
            }
            model = VirtualPatientModel(params)
            
            # Stabilize for a bit
            for _ in range(30):
                model.step(1.0, insulin_u_hr=1.0, carbs_mg=0, bolus_u=0)
                
            cgm_data = []
            
            # Simulate generic 4 hour response (240 mins)
            for m in range(240):
                # Apply treatments only at minute 0
                c_mg = (carbs_g * 1000.0) if m == 0 else 0
                b_u = bolus_u if m == 0 else 0
                
                model.step(1.0, insulin_u_hr=1.0, carbs_mg=c_mg, bolus_u=b_u)
                
                # Sample every 5 mins
                if m % 5 == 0:
                    cgm_data.append(model.read_cgm())
                    
            self.send_json({"cgm": cgm_data})
        except Exception as e:
            self.send_json({"error": str(e)})

    def handle_api_stats(self):
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()

            stats = {
                "patients": {
                    "list": []
                }
            }
            patients = cur.execute("SELECT patient_id, label FROM virtual_patients ORDER BY created_at DESC LIMIT 20").fetchall()
            stats["patients"]["list"] = [{"id": p["patient_id"], "label": p["label"]} for p in patients]

            self.send_json(stats)
            conn.close()
        except Exception as e:
            self.send_error(500, str(e))

    def handle_api_patient_data(self, patient_id):
        if not patient_id:
            self.send_error(400, "Missing patient id")
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            rows = cur.execute("""
                SELECT timestamp_utc, glucose_value 
                FROM cgm_readings 
                WHERE patient_id = ? 
                ORDER BY timestamp_utc ASC LIMIT 2000
            """, (patient_id,)).fetchall()
            data = {"cgm": [{"t": r[0], "v": r[1]} for r in rows]}
            self.send_json(data)
            conn.close()
        except Exception as e:
            self.send_error(500, str(e))

    def send_json(self, data):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

def run():
    print(f"Starting Operator Dashboard at http://localhost:{PORT}")
    with socketserver.ThreadingTCPServer(("", PORT), DashboardHandler) as httpd:
        httpd.allow_reuse_address = True
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        print("Server stopped.")

if __name__ == "__main__":
    run()
