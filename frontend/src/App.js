import React, { useState, useEffect } from 'react';
import { 
  AlertTriangle, Flame, Thermometer, Mic, Magnet, 
  Battery, Wifi, MapPin, Activity, Eye 
} from 'lucide-react';

export default function App() {
  const [telemetry, setTelemetry] = useState({
    rover: { x: 50, y: 50, battery: 100, status: 'Initializing' },
    environment: { temp: 25.0, humidity: 45, flame: false, magnetic_anomaly: false, sos_triggered: false },
    safety: { fallen_worker_sos: false, fall_duration_s: 0, fallen_location: null, state: 'patrol', people_in_frame: 0, total_unique_people: 0 },
    workers: [],
    eventLog: []
  });

  const [isTrackingActive, setIsTrackingActive] = useState(false);
  const [connectionError, setConnectionError] = useState(false);

  // Live camera feed (MJPEG straight from the rover over the LAN — NOT via Firebase).
  // Set REACT_APP_CAMERA_URL, or paste the rover IP in the field on the camera card.
  const [cameraUrl, setCameraUrl] = useState(
    process.env.REACT_APP_CAMERA_URL || 'http://localhost:8090/stream');
  const [camOnline, setCamOnline] = useState(true);
  const [camKey, setCamKey] = useState(0);

  useEffect(() => {
    if (!isTrackingActive) return;

    const fetchTelemetry = async () => {
      try {
        const response = await fetch('http://localhost:8000/api/telemetry');
        if (!response.ok) throw new Error("Network response was not ok");
        const data = await response.json();
        setTelemetry(data);
        setConnectionError(false);
      } catch (error) {
        console.error("API Connection Failed:", error);
        setConnectionError(true);
      }
    };

    fetchTelemetry();
    const interval = setInterval(fetchTelemetry, 1000);
    return () => clearInterval(interval);
  }, [isTrackingActive]);

  const isEmergency = telemetry.environment.flame || telemetry.environment.temp > 45;
  const safety = telemetry.safety || {};
  const fallSos = safety.fallen_worker_sos;
  const fallUnresponsive = (safety.fall_duration_s || 0) >= 10;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-200 p-4 font-sans selection:bg-cyan-900">
      <header className="flex items-center justify-between border-b border-slate-800 pb-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-cyan-400 tracking-tight flex items-center gap-2">
            <Activity className="w-6 h-6" /> MTU Facility Guardian
          </h1>
          <p className="text-slate-500 text-sm">Spatial Operations Center | Zone 2</p>
        </div>
        
        <div className="flex gap-4">
          <button 
            onClick={() => setIsTrackingActive(!isTrackingActive)}
            className={`px-4 py-2 rounded font-medium transition-colors ${isTrackingActive ? 'bg-rose-900/50 text-rose-400 border border-rose-800' : 'bg-cyan-900/50 text-cyan-400 border border-cyan-800'}`}
          >
            {isTrackingActive ? 'Stop Uplink' : 'Initialize Tracking'}
          </button>
          
          <div className={`flex items-center gap-2 px-3 py-1 bg-slate-900 border border-slate-800 rounded transition-colors ${connectionError ? 'text-rose-500' : 'text-green-500'}`}>
            <Wifi className="w-4 h-4" />
            <span className="text-xs font-mono">
              {isTrackingActive ? (connectionError ? 'API OFFLINE' : 'UPLINK SECURE') : 'STANDBY'}
            </span>
          </div>
          
          <div className="flex items-center gap-2 px-3 py-1 bg-slate-900 border border-slate-800 rounded">
            <Battery className="w-4 h-4 text-cyan-500" />
            <span className="text-xs font-mono text-cyan-500">{telemetry.rover.battery.toFixed(0)}%</span>
          </div>
        </div>
      </header>

      {fallSos && (
        <div className="bg-amber-500 text-slate-950 p-4 rounded-lg mb-6 flex items-center justify-between animate-pulse">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-8 h-8" />
            <div>
              <h2 className="font-bold text-lg">
                {fallUnresponsive ? 'WORKER DOWN — UNRESPONSIVE' : 'WORKER DOWN — RESPONDING'}
              </h2>
              <p className="text-amber-950 text-sm">
                Rover en route to fallen worker ({String(safety.state || 'sos_approach').replace(/_/g, ' ')}). Responders dispatched to rover location.
              </p>
            </div>
          </div>
          <div className="text-3xl font-bold font-mono">
            {Math.round(safety.fall_duration_s || 0)}s
          </div>
        </div>
      )}

      {isEmergency && (
        <div className="bg-rose-600 text-white p-4 rounded-lg mb-6 flex items-center justify-between animate-pulse">
          <div className="flex items-center gap-3">
            <Flame className="w-8 h-8" />
            <div>
              <h2 className="font-bold text-lg">CRITICAL THERMAL ANOMALY</h2>
              <p className="text-rose-100 text-sm">Evacuate Line of Fire immediately.</p>
            </div>
          </div>
          <div className="text-3xl font-bold font-mono">
            {telemetry.environment.temp.toFixed(1)}°C
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <div className="flex justify-between items-center mb-4">
              <h2 className="font-semibold text-slate-300 flex items-center gap-2">
                <Eye className="w-5 h-5 text-cyan-500" /> Rover Camera — Live AI Feed
              </h2>
              <input
                value={cameraUrl}
                onChange={(e) => setCameraUrl(e.target.value)}
                className="text-xs font-mono bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-400 w-60 focus:outline-none focus:border-cyan-700"
                placeholder="http://<rover-ip>:8090/stream"
              />
            </div>
            <div className="relative w-full aspect-video bg-slate-950 border border-slate-800 rounded-lg overflow-hidden flex items-center justify-center">
              {camOnline ? (
                <img
                  key={camKey}
                  src={cameraUrl}
                  alt="Rover camera"
                  className="w-full h-full object-contain"
                  onError={() => setCamOnline(false)}
                />
              ) : (
                <div className="text-center text-slate-600">
                  <Eye className="w-10 h-10 mx-auto mb-2 opacity-40" />
                  <p className="text-sm">Camera offline — start the rover vision feed</p>
                  <button
                    onClick={() => { setCamKey((k) => k + 1); setCamOnline(true); }}
                    className="mt-3 px-3 py-1 text-xs rounded bg-cyan-900/50 text-cyan-400 border border-cyan-800"
                  >
                    Reconnect
                  </button>
                </div>
              )}
              {camOnline && fallSos && (
                <div className="absolute top-2 left-2 bg-amber-500 text-slate-950 text-xs font-bold px-2 py-1 rounded animate-pulse">
                  ● TRACKING FALLEN WORKER
                </div>
              )}
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <div className="flex justify-between items-center mb-4">
              <h2 className="font-semibold text-slate-300 flex items-center gap-2">
                <MapPin className="w-5 h-5 text-cyan-500" /> Live SLAM Coordinates
              </h2>
              <span className="text-xs font-mono text-slate-500">X: {telemetry.rover.x.toFixed(1)} Y: {telemetry.rover.y.toFixed(1)}</span>
            </div>
            
            <div className="relative w-full aspect-video bg-slate-950 border border-slate-800 rounded-lg overflow-hidden">
              <div className="absolute inset-0 opacity-10" style={{ backgroundImage: 'linear-gradient(#334155 1px, transparent 1px), linear-gradient(90deg, #334155 1px, transparent 1px)', backgroundSize: '40px 40px' }}></div>
              <div className="absolute top-[20%] left-[30%] w-[40%] h-[50%] border-2 border-dashed border-rose-500/30 bg-rose-500/5 rounded flex items-center justify-center">
                <span className="text-rose-500/50 font-mono text-xs font-bold uppercase tracking-widest">Hazard Zone</span>
              </div>

              {telemetry.workers.map((worker, index) => (
                <div 
                  key={worker.id || index}
                  className={`absolute w-4 h-4 -ml-2 -mt-2 rounded-full shadow-[0_0_15px_rgba(0,0,0,0.5)] transition-all duration-500 ease-in-out ${worker.compliant ? 'bg-emerald-400 shadow-emerald-400/50' : 'bg-rose-500 shadow-rose-500/50 animate-pulse'}`}
                  style={{ left: `${(worker.x / 50) * 100}%`, top: `${(worker.y / 50) * 100}%` }}
                >
                  <span className="absolute top-5 left-1/2 -translate-x-1/2 bg-slate-800 px-1.5 py-0.5 rounded text-[10px] font-mono text-slate-300 border border-slate-700">
                    {worker.id}
                  </span>
                </div>
              ))}

              <div 
                className="absolute w-6 h-6 -ml-3 -mt-3 bg-cyan-500 rounded flex items-center justify-center shadow-[0_0_20px_rgba(6,182,212,0.6)] transition-all duration-500 ease-out z-10"
                style={{ left: `${(telemetry.rover.x / 50) * 100}%`, top: `${(telemetry.rover.y / 50) * 100}%` }}
              >
                <div className="w-2 h-2 bg-white rounded-full"></div>
              </div>
            </div>
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5">
            <h2 className="font-semibold text-slate-300 flex items-center gap-2 mb-4">
              <AlertTriangle className="w-5 h-5 text-rose-500" /> PPE Violations Log
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-slate-500 uppercase bg-slate-950/50 border-y border-slate-800">
                  <tr>
                    <th className="px-4 py-3">Worker ID</th>
                    <th className="px-4 py-3">Missing Gear</th>
                    <th className="px-4 py-3">Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {telemetry.workers.filter(w => !w.compliant).length === 0 && (
                    <tr><td colSpan="3" className="px-4 py-6 text-center text-slate-500">Perimeter clear. No breaches.</td></tr>
                  )}
                  {telemetry.workers.filter(w => !w.compliant).map((worker, i) => (
                    <tr key={i} className="border-b border-slate-800/50 bg-rose-950/10">
                      <td className="px-4 py-3 font-mono text-rose-400">{worker.id}</td>
                      <td className="px-4 py-3 text-slate-300">{worker.missing.join(', ')}</td>
                      <td className="px-4 py-3 font-mono text-slate-400">{worker.duration}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="lg:col-span-4 space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
            <h2 className="font-semibold text-slate-300 flex items-center gap-2 mb-2">
              <Thermometer className="w-5 h-5 text-cyan-500" /> Environmental Sensors
            </h2>
            <div className={`p-4 rounded-lg border flex justify-between items-center transition-colors ${isEmergency ? 'bg-rose-950 border-rose-800' : 'bg-slate-950 border-slate-800'}`}>
              <div className="flex flex-col">
                <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">Ambient Temp</span>
                <span className={`text-2xl font-bold font-mono ${isEmergency ? 'text-rose-400' : 'text-slate-200'}`}>
                  {telemetry.environment.temp.toFixed(1)}°C
                </span>
              </div>
              <Thermometer className={`w-8 h-8 ${isEmergency ? 'text-rose-500 animate-pulse' : 'text-slate-600'}`} />
            </div>
          </div>
          
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex-1 min-h-[250px] flex flex-col">
            <h2 className="font-semibold text-slate-300 text-sm mb-4">SYSTEM LOG</h2>
            <div className="flex-1 space-y-3 overflow-y-auto font-mono text-[11px]">
              {telemetry.eventLog.map((log, i) => (
                <div key={i} className="flex gap-3 text-slate-400">
                  <span className={`${log.type === 'RESOLVED' ? 'text-emerald-400' : 'text-cyan-600'}`}>
                    [{log.type}]
                  </span>
                  <span className="text-slate-300">{log.msg}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}