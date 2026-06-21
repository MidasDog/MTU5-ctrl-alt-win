# 🛡️ MTU Facility Guardian — Spatial Operations Center

A real-time, end-to-end safety monitoring dashboard designed for hazardous industrial environments (Electroplating Zone 2). This system tracks autonomous rover telemetry, environmental hazards (thermal anomalies), and live PPE compliance violations using simulated edge-inference data mapped to a 2D SLAM grid.

## 🏗️ Architecture Stack

This project strictly enforces a decoupling of the frontend UI, the backend API, and the hardware telemetry generators.

* **Frontend UI:** React 18, Tailwind CSS, Lucide React (Asynchronous state management).
* **API Middleware:** Python 3.13, FastAPI, Uvicorn (Stateless REST API).
* **Database Engine:** Google Cloud Firebase Firestore (Real-time NoSQL).
* **Hardware/Simulation:** Python (Stateful payload generation replicating Raspberry Pi edge computing).

---

## 📂 Repository Structure

```text
CTRL-ALT-WIN/
├── config/
│   └── serviceAccountKey.json       # Firebase Admin SDK Credentials (GIT-IGNORED)
├── frontend/                        # React SPA Ecosystem
│   ├── public/
│   │   └── index.html               # React mount point
│   ├── src/
│   │   ├── App.js                   # Primary dashboard component
│   │   ├── index.css                # Tailwind directives & baseline styles
│   │   └── index.js                 # React initialization script
│   ├── package.json
│   └── tailwind.config.js
├── simulators/
│   └── stateful_simulator.py        # Mocks Raspberry Pi hardware & PPE violations
├── win/                             # Python Virtual Environment (GIT-IGNORED)
├── .gitignore                       # Security exclusions
├── requirements.txt                 # Backend Python dependencies
└── server.py                        # FastAPI bridge connecting React to Firestore
