import { useEffect, useMemo, useRef, useState } from "react";
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
} from "firebase/auth";
import { auth, googleProvider } from "./firebase";
import { downloadReportPdf, getAttendance, getDashboard, markAttendance } from "./api";

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

export default function App() {
  const [user, setUser] = useState(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [token, setToken] = useState("");

  const [dashboard, setDashboard] = useState(null);
  const [attendanceRows, setAttendanceRows] = useState([]);

  const [subject, setSubject] = useState("Mathematics");
  const [period, setPeriod] = useState("P1");
  const [date, setDate] = useState(todayIso());
  const [scanLoading, setScanLoading] = useState(false);

  const videoRef = useRef(null);
  const streamRef = useRef(null);

  useEffect(() => {
    return onAuthStateChanged(auth, async (nextUser) => {
      setUser(nextUser);
      if (!nextUser) {
        setToken("");
        setDashboard(null);
        setAttendanceRows([]);
        stopCamera();
        return;
      }
      const idToken = await nextUser.getIdToken();
      setToken(idToken);
    });
  }, []);

  const roleLabel = useMemo(() => (user?.email ? user.email : "Unknown user"), [user]);

  useEffect(() => {
    if (!token) return;
    refreshData(token);
  }, [token]);

  async function refreshData(authToken = token) {
    try {
      const [dashboardData, attendanceData] = await Promise.all([
        getDashboard(authToken),
        getAttendance(authToken),
      ]);
      setDashboard(dashboardData);
      setAttendanceRows(attendanceData.results || []);
    } catch (err) {
      setError(err.message);
    }
  }

  async function updateTokenFromUser(nextUser) {
    const idToken = await nextUser.getIdToken();
    setToken(idToken);
    return idToken;
  }

  async function loginWithEmail(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await signInWithEmailAndPassword(auth, email, password);
      await updateTokenFromUser(result.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loginWithGoogle() {
    setError("");
    setLoading(true);
    try {
      const result = await signInWithPopup(auth, googleProvider);
      await updateTokenFromUser(result.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function startCamera() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
    } catch (err) {
      setError("Unable to access camera. Check browser permissions.");
    }
  }

  function stopCamera() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }

  function captureFrame() {
    if (!videoRef.current) return null;
    const video = videoRef.current;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.9);
  }

  async function submitFaceAttendance() {
    setError("");
    if (!token) return;

    const frame = captureFrame();
    if (!frame) {
      setError("No camera frame available. Start camera first.");
      return;
    }

    setScanLoading(true);
    try {
      await markAttendance(token, {
        mode: "face",
        subject,
        period,
        date,
        images: [frame],
      });
      await refreshData(token);
    } catch (err) {
      setError(err.message);
    } finally {
      setScanLoading(false);
    }
  }

  async function handleDownloadReport() {
    try {
      await downloadReportPdf(token);
    } catch (err) {
      setError(err.message);
    }
  }

  if (!user) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <h1>VITS Attendance</h1>
          <p>Secure sign in with Firebase Authentication.</p>
          <form onSubmit={loginWithEmail}>
            <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" type="email" required />
            <input value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" type="password" required />
            <button type="submit" disabled={loading}>{loading ? "Signing in..." : "Sign in"}</button>
          </form>
          <button onClick={loginWithGoogle} disabled={loading} className="ghost">Continue with Google</button>
          {error && <small className="error">{error}</small>}
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header>
        <div>
          <h1>Attendance Dashboard</h1>
          <p>{roleLabel}</p>
        </div>
        <button className="ghost" onClick={() => signOut(auth)}>Log out</button>
      </header>

      {error && <small className="error">{error}</small>}

      <section className="stats-grid">
        <article><h3>Students</h3><strong>{dashboard?.stats?.students ?? "-"}</strong></article>
        <article><h3>Faculty</h3><strong>{dashboard?.stats?.faculty ?? "-"}</strong></article>
        <article><h3>Attendance %</h3><strong>{dashboard?.stats?.attendance_pct ?? "-"}</strong></article>
        <article><h3>Fee Collection %</h3><strong>{dashboard?.stats?.fee_collection_pct ?? "-"}</strong></article>
      </section>

      <section className="panel">
        <h2>Face Attendance Capture</h2>
        <div className="controls">
          <input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" />
          <select value={period} onChange={(e) => setPeriod(e.target.value)}>
            <option value="P1">P1</option>
            <option value="P2">P2</option>
            <option value="P3">P3</option>
            <option value="P4">P4</option>
            <option value="P5">P5</option>
            <option value="P6">P6</option>
            <option value="P7">P7</option>
            <option value="P8">P8</option>
          </select>
          <input value={date} onChange={(e) => setDate(e.target.value)} type="date" />
          <button onClick={startCamera}>Start Camera</button>
          <button className="ghost" onClick={stopCamera}>Stop Camera</button>
          <button onClick={submitFaceAttendance} disabled={scanLoading}>{scanLoading ? "Recognizing..." : "Mark Attendance"}</button>
          <button className="ghost" onClick={handleDownloadReport}>Download PDF Report</button>
        </div>
        <video ref={videoRef} autoPlay muted playsInline className="video" />
      </section>

      <section className="panel">
        <h2>Recent Attendance</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Roll Number</th>
                <th>Name</th>
                <th>Subject</th>
                <th>Period</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {attendanceRows.slice(0, 20).map((row) => (
                <tr key={row.id}>
                  <td>{row.date}</td>
                  <td>{row.roll_number}</td>
                  <td>{row.student_name}</td>
                  <td>{row.subject}</td>
                  <td>{row.period}</td>
                  <td>{row.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
