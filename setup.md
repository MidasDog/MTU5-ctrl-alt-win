## ⚙️ Prerequisites & Setup

### 1. Security Credentials
You must possess a valid Google Cloud Service Account key to communicate with the Firestore database.
1. Obtain the `serviceAccountKey.json` file from your project administrator.
2. Place it exactly at: `CTRL-ALT-WIN/config/serviceAccountKey.json`.
3. **DO NOT commit this file to version control.**

### 2. Backend Environment (Python API & Simulators)
Navigate to the root directory (`CTRL-ALT-WIN`) and initialize the Python environment:

\`\`\`bash
# Activate the virtual environment
source win/bin/activate     # macOS/Linux
# OR: win\Scripts\activate  # Windows

# Install required API and Firebase libraries
pip install -r requirements.txt
\`\`\`

### 3. Frontend Environment (React UI)
Navigate to the frontend directory to install the React and Tailwind build dependencies:

\`\`\`bash
cd frontend
npm install
\`\`\`

---

## 🚀 Execution Protocol

To prevent fetch errors or silent schema failures, the microservices must be initialized in the following sequence using **three separate terminal windows**.

SKIP TERMINAL 1 IF RUNNING FROM PI
### Terminal 1: Initialize the Hardware Simulator
Simulates the Raspberry Pi pushing live coordinates, thermal data, and PPE tracking to Firestore at 2Hz.
\`\`\`bash
# From the project root
source win/bin/activate
cd simulators
python stateful_simulator.py
\`\`\`


START HERE
### Terminal 2: Initialize the API Bridge
Stands up the FastAPI middleware on `localhost:8000` to securely query Firestore and serve flattened JSON payloads to the frontend.
\`\`\`bash
# From the project root
source win/bin/activate
python server.py
\`\`\`

### Terminal 3: Initialize the Operations Dashboard
Compiles the React application and launches the development server on `localhost:3000`.
\`\`\`bash
# From the frontend directory
cd frontend
npm start
\`\`\`

### Dashboard Activation
Once the browser automatically opens `http://localhost:3000`, the dashboard will be in **STANDBY** mode. Click the **Initialize Tracking** button in the top right corner to establish the API uplink and begin visualizing the real-time data stream.