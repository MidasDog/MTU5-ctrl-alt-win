import streamlit as st
import pandas as pd
import plotly.express as px
import firebase_admin
from firebase_admin import credentials, firestore

# 1. Initialize Firebase Admin SDK
if not firebase_admin._apps:
    cred = credentials.Certificate("config/serviceAccountKey.json")
    firebase_admin.initialize_app(cred)
db = firestore.client()

st.set_page_config(page_title="MTU Safety Dashboard", layout="wide")
st.title("🛡️ MTU Facility Guardian — Spatial Operations Center")

# --- SECTION 1: REAL-TIME TELEMETRY (Refreshes every 1 second) ---
@st.fragment(run_every=1)
def render_live_telemetry():
    doc_ref = db.collection("rover").document("live")
    doc = doc_ref.get()
    
    if doc.exists:
        data = doc.to_dict() or {}
        
        # 1. Navigation Map Extraction
        nav = data.get("navigation", {})
        x_val = nav.get("x_coord", 0)
        y_val = nav.get("y_coord", 0)
        
        # 2. Environment Sensors Map Extraction (Schema corrected here)
        env = data.get("environment_sensors", {})
        ambient_temp = env.get("ambient_temp_c", 0)
        flame_detected = env.get("flame_detected", False)
        
        # 3. Vision Analytics Map Extraction
        vision = data.get("vision_analytics", {})
        people_count = vision.get("current_people_in_frame", 0)
        
        # 4. Rover System Map Extraction
        rover_sys = data.get("rover_system", {})
        battery = rover_sys.get("battery_pct", 0)
        
        # Render Metrics
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("🌡️ Ambient Temp", f"{ambient_temp} °C")
        col2.metric("👥 Workers in Frame", f"{people_count}")
        col3.metric("🔋 Rover Battery", f"{battery}%")
        col4.metric("📍 Rover Location", f"X: {x_val} | Y: {y_val}")
        
        # Hazard Logic
        if flame_detected or ambient_temp > 45:
            st.error("🚨 CRITICAL HAZARD: Thermal thresholds breached in active patrol zone!")
    else:
        st.warning("Awaiting rover telemetry stream...")

render_live_telemetry()
st.markdown("---")

# --- SECTION 2: ACTIVE SPATIAL TRACKING ---
st.subheader("📍 Live Shop Floor Spatial Heatmap")

# Read from the ACTIVE violations collection
active_ref = db.collection("violations_active").stream()
active_data = []

for doc in active_ref:
    v = doc.to_dict()
    active_data.append({
        "Worker ID": v["tracking_meta"]["camera_temp_id"],
        "Zone": v["spatial_fusion"]["assigned_zone"],
        "Missing Gear": ", ".join(v["compliance"]["missing_gear"]),
        "Duration (s)": v["temporal"]["duration_seconds"],
        "Severity": v["compliance"]["severity_level"],
        "X": v["spatial_fusion"]["current_coordinates"]["x"],
        "Y": v["spatial_fusion"]["current_coordinates"]["y"]
    })

if active_data:
    df_active = pd.DataFrame(active_data)
    
    # 1. Render the Spatial Map
    fig = px.scatter(
        df_active, x="X", y="Y", text="Worker ID", color="Severity",
        color_discrete_map={"CRITICAL": "red", "WARNING": "orange"},
        range_x=[0, 50], range_y=[0, 50], title="Real-Time PPE Breaches in Line of Fire"
    )
    fig.update_traces(marker=dict(size=15, line=dict(width=2, color='DarkSlateGrey')))
    st.plotly_chart(fig, use_container_width=True)
    
    # 2. Render the Active Threat Matrix
    st.dataframe(df_active[["Worker ID", "Zone", "Missing Gear", "Duration (s)", "Severity"]], use_container_width=True)
else:
    st.success("✅ Perimeter Clear: No active compliance violations detected.")

st.markdown("---")

# --- SECTION 3: HISTORICAL SHIFT LOG ---
st.subheader("📋 Shift Resolution History")

# Read from the HISTORY collection
history_ref = db.collection("violations_history").order_by("end_time", direction=firestore.Query.DESCENDING).limit(5)
history_docs = history_ref.stream()

history_list = []
for h_doc in history_docs:
    h_data = h_doc.to_dict()
    history_list.append({
        "Timestamp": pd.to_datetime(h_data.get("end_time"), unit='s'),
        "Worker ID": h_data.get("worker_id"),
        "Zone": h_data.get("zone"),
        "Duration (s)": h_data.get("total_duration_seconds"),
        "Resolution": h_data.get("resolution_trigger")
    })

if history_list:
    st.dataframe(pd.DataFrame(history_list), use_container_width=True)
else:
    st.info("No historical events logged for this shift yet.")