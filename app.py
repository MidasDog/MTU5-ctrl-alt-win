import streamlit as st
import firebase_admin
from firebase_admin import credentials, firestore
import json

if not firebase_admin._apps:
    # 1. Attempt to load from Streamlit Secrets (for Cloud Deployment)
    if "firebase" in st.secrets:
        # Streamlit secrets stores the JSON as a dictionary
        cred_dict = dict(st.secrets["firebase"])
        cred = credentials.Certificate(cred_dict)
    # 2. Fallback to local file (for Local Development)
    else:
        try:
            cred = credentials.Certificate("serviceAccountKey.json")
        except FileNotFoundError:
            st.error("Critical: 'serviceAccountKey.json' missing and no Streamlit Secrets found.")
            st.stop()
            
    firebase_admin.initialize_app(cred)

db = firestore.client()

st.set_page_config(page_title="MTU Safety Dashboard", layout="wide")
st.title("🛡️ MTU Facility Guardian — Firestore Sync")

# 2. Read Real-Time Telemetry from `telemetry_latest`
@st.fragment(run_every=1) # Reruns this specific block every 1 second without reloading the whole page
def render_live_metrics():
    doc_ref = db.collection("telemetry_latest").document("active_rover")
    doc = doc_ref.get()
    
    # Safer extraction loop for live metrics
    if doc.exists:
        data = doc.to_dict() or {}
        
        # Force evaluation to dict even if stored as null/None in DB
        nav = data.get("navigation") or {}
        env = data.get("environment_sensors") or {}
        vision = data.get("vision_analytics") or {}
        
        ambient_temp = env.get('ambient_temp_c', 0)
        people_count = vision.get('current_people_in_frame', 0)
        x_coord = nav.get('x_coord', 0)
        y_coord = nav.get('y_coord', 0)
        
        col1, col2, col3 = st.columns(3)
        col1.metric("🌡️ Ambient Temperature", f"{ambient_temp} °C")
        col2.metric("👥 People in Frame", f"{people_count}")
        col3.metric("📍 Coordinates", f"X: {x_coord} | Y: {y_coord}")
        
        if env.get("flame_detected") or ambient_temp > 45:
            st.error("🚨 CRITICAL ENV HAZARD DETECTED ON SHOP FLOOR")
    else:
        st.warning("Waiting for data stream from Rover...")

render_live_metrics()

st.markdown("---")

# 3. Read Historical Violations for the Shift Summary Table
st.subheader("📋 Active & Historical Safety Breaches")

violations_ref = db.collection("violations_log").order_by("timestamp", direction=firestore.Query.DESCENDING).limit(10)
violations_docs = violations_ref.stream()

violations_list = []
for v_doc in violations_docs:
    v_data = v_doc.to_dict()
    violations_list.append({
        "Timestamp": pd.to_datetime(v_data.get("timestamp"), unit='s'),
        "Worker ID": v_data.get("temp_id"),
        "Missing Equipment": ", ".join(v_data.get("missing_gear", [])),
        "Location": f"({v_data.get('coordinates', {}).get('x')}, {v_data.get('coordinates', {}).get('y')})"
    })

if violations_list:
    df = pd.DataFrame(violations_list)
    st.dataframe(df, use_container_width=True)
else:
    st.success("No compliance breaches logged for this shift.")