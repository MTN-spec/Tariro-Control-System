import streamlit as st
import sqlite3
import pandas as pd
import json
import os
import sys
from datetime import datetime, timedelta
import plotly.graph_objects as go

# Add project root to sys path so we can import src
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.simulation.patient_model import VirtualPatientModel

st.set_page_config(
    page_title="Closed-Loop Monitor",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Premium Custom CSS
st.markdown("""
<style>
    :root {
        --primary-color: #10b981;
    }
    .stApp {
        background-color: #0b0f19;
        color: #f8fafc;
    }
    .metric-card {
        background-color: rgba(22, 28, 45, 0.6);
        border: 1px solid rgba(255, 255, 255, 0.05);
        border-radius: 16px;
        padding: 20px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.2);
        text-align: center;
    }
    .metric-value {
        font-size: 2.5rem;
        font-weight: 700;
        color: #f8fafc;
    }
    .metric-label {
        color: #94a3b8;
        font-size: 1rem;
        font-weight: 500;
        margin-bottom: 5px;
    }
</style>
""", unsafe_allow_html=True)

DB_PATH = os.path.join(PROJECT_ROOT, "t1d_study_database.db")

@st.cache_data
def get_patients():
    try:
        conn = sqlite3.connect(DB_PATH)
        df = pd.read_sql_query("SELECT patient_id, label FROM virtual_patients ORDER BY created_at DESC LIMIT 20", conn)
        conn.close()
        return df
    except Exception as e:
        return pd.DataFrame()

def load_patient_cgm(patient_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        df = pd.read_sql_query(
            "SELECT timestamp_utc as t, glucose_value as v FROM cgm_readings WHERE patient_id = ? ORDER BY timestamp_utc ASC LIMIT 2000",
            conn, params=(patient_id,)
        )
        conn.close()
        df['t'] = pd.to_datetime(df['t'])
        return df
    except Exception as e:
        return pd.DataFrame()

# Header
st.title("🧬 Closed-Loop Control Monitor")
st.markdown("### Operator Dashboard")

patients_df = get_patients()
if patients_df.empty:
    st.error("Could not load patient profiles from local database.")
    st.stop()

patient_options = patients_df.set_index('patient_id')['label'].to_dict()
selected_pid = st.sidebar.selectbox("Select Patient Profile", options=list(patient_options.keys()), format_func=lambda x: patient_options[x])

# Session state for simulated data
if 'simulated_data' not in st.session_state:
    st.session_state.simulated_data = pd.DataFrame(columns=['t', 'v'])
if 'active_patient' not in st.session_state or st.session_state.active_patient != selected_pid:
    st.session_state.simulated_data = pd.DataFrame(columns=['t', 'v'])
    st.session_state.active_patient = selected_pid

# Combine historical and simulated data
historical_data = load_patient_cgm(selected_pid)
if not historical_data.empty:
    step = max(1, len(historical_data) // 200)
    historical_data = historical_data.iloc[::step].copy()

combined_data = pd.concat([historical_data, st.session_state.simulated_data], ignore_index=True)

if not combined_data.empty:
    current_glucose = round(combined_data['v'].iloc[-1])
    
    # Calculate TIR
    in_range = ((combined_data['v'] >= 70) & (combined_data['v'] <= 180)).sum()
    below_range = (combined_data['v'] < 70).sum()
    total = len(combined_data)
    
    tir = (in_range / total) * 100 if total > 0 else 0
    tbr = (below_range / total) * 100 if total > 0 else 0
    
    if current_glucose < 70:
        safety_status = "Hypo Risk"
        safety_color = "#ef4444" 
    elif current_glucose > 180:
        safety_status = "Hyperglycaemia"
        safety_color = "#f59e0b"
    else:
        safety_status = "Review Hypo Risk" if tbr > 4 else "Stable"
        safety_color = "#f59e0b" if tbr > 4 else "#10b981"

    col1, col2, col3 = st.columns(3)
    
    col1.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">Current Glucose</div>
        <div class="metric-value">{current_glucose} <span style="font-size: 1rem; color: #94a3b8;">mg/dL</span></div>
    </div>
    """, unsafe_allow_html=True)
    
    col2.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">Time in Range (TIR)</div>
        <div class="metric-value">{tir:.1f} <span style="font-size: 1rem; color: #94a3b8;">%</span></div>
    </div>
    """, unsafe_allow_html=True)
    
    col3.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">Safety Status</div>
        <div class="metric-value" style="color: {safety_color};">{safety_status}</div>
    </div>
    """, unsafe_allow_html=True)

    st.write("---")
    
    st.subheader("Continuous Glucose Dynamics")
    
    fig = go.Figure()
    
    # Target Range Area
    fig.add_hrect(
        y0=70, y1=180, line_width=0, fillcolor="rgba(16, 185, 129, 0.1)", opacity=0.5,
        annotation_text="Target Range", annotation_position="top left",
        annotation_font_color="rgba(16, 185, 129, 0.5)"
    )
    
    fig.add_trace(go.Scatter(
        x=combined_data['t'], 
        y=combined_data['v'],
        mode='lines',
        line=dict(color='#10b981', width=3),
        fill='tozeroy',
        fillcolor='rgba(16, 185, 129, 0.1)',
        name='Glucose (mg/dL)'
    ))
    
    fig.update_layout(
        plot_bgcolor='rgba(0,0,0,0)',
        paper_bgcolor='rgba(0,0,0,0)',
        font=dict(color='#94a3b8'),
        xaxis=dict(showgrid=False),
        yaxis=dict(gridcolor='rgba(255,255,255,0.05)', range=[40, max(250, combined_data['v'].max() + 20)]),
        height=400,
        margin=dict(l=0, r=0, t=10, b=0)
    )
    st.plotly_chart(fig, use_container_width=True)

# Control Panel
st.sidebar.markdown("---")
st.sidebar.subheader("Live Simulation Trigger")
st.sidebar.markdown("Enter parameters to trigger a live 4-hour simulated physiological response.")

with st.sidebar.form("sim_form"):
    input_carbs = st.number_input("Meal Intake (Carbs g)", value=45.0, min_value=0.0)
    input_bolus = st.number_input("Manual Bolus (Units)", value=0.0, min_value=0.0, step=0.5)
    submit_btn = st.form_submit_button("Inject & Monitor Response")

if submit_btn:
    with st.spinner("Simulating physiological response..."):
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
        
        # Stabilize
        for _ in range(30):
            model.step(1.0, insulin_u_hr=1.0, carbs_mg=0, bolus_u=0)
            
        cgm_data = []
        for m in range(240):
            c_mg = (input_carbs * 1000.0) if m == 0 else 0
            b_u = input_bolus if m == 0 else 0
            model.step(1.0, insulin_u_hr=1.0, carbs_mg=c_mg, bolus_u=b_u)
            if m % 5 == 0:
                cgm_data.append(model.read_cgm())
        
        last_t = combined_data['t'].iloc[-1] if not combined_data.empty else datetime.now()
        new_times = [last_t + timedelta(minutes=5*(i+1)) for i in range(len(cgm_data))]
        
        new_df = pd.DataFrame({'t': new_times, 'v': cgm_data})
        st.session_state.simulated_data = pd.concat([st.session_state.simulated_data, new_df], ignore_index=True)
        
    st.rerun()
