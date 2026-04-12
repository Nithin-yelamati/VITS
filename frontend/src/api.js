const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api").replace(/\/+$/, "");

async function apiRequest(path, { method = "GET", token, body } = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  const contentType = response.headers.get("content-type") || "";
  if (!response.ok) {
    const payload = contentType.includes("application/json") ? await response.json() : { detail: "Request failed." };
    throw new Error(payload.detail || "Request failed.");
  }

  return contentType.includes("application/json") ? response.json() : response.blob();
}

export function getDashboard(token) {
  return apiRequest("/dashboard/", { token });
}

export function markAttendance(token, payload) {
  return apiRequest("/mark-attendance/", { method: "POST", token, body: payload });
}

export function getAttendance(token, query = "") {
  return apiRequest(`/get-attendance/${query ? `?${query}` : ""}`, { token });
}

export async function downloadReportPdf(token) {
  const blob = await apiRequest("/generate-report/?type=pdf", { token });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "attendance_report.pdf";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
