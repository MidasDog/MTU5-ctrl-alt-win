import firebase_admin
from firebase_admin import credentials, firestore
import sys

try:
    print("Step 1: Loading credentials...")
    cred = credentials.Certificate("serviceAccountKey.json")
    
    print("Step 2: Initializing Firebase Admin SDK...")
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    
    print("Step 3: Testing live connection (Reading 'telemetry_latest/active_rover')...")
    doc_ref = db.collection("telemetry_latest").document("active_rover")
    doc = doc_ref.get()
    
    if doc.exists:
        print("✅ SUCCESS: Connected to Firestore successfully!")
        print(f"Data payload retrieved: {doc.to_dict()}")
    else:
        print("⚠️ PARTIAL SUCCESS: Connected to Firestore, but document 'telemetry_latest/active_rover' does not exist.")
        
except FileNotFoundError:
    print("❌ ERROR: 'serviceAccountKey.json' file not found in the current directory.", file=sys.stderr)
except Exception as e:
    print(f"❌ CRITICAL CONNECTION ERROR: {e}", file=sys.stderr)