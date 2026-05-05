const API_BASE = 'http://127.0.0.1:5000/api';

// Helper to make API calls with token
async function apiCall(endpoint, method = 'GET', body = null, token = null) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(`${API_BASE}${endpoint}`, {
        method,
        headers,
        body: body ? JSON.stringify(body) : null
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Request failed');
    return data;
}

// Check if user is logged in and redirect if not
function requireAuth(redirectTo = 'login.html') {
    const token = localStorage.getItem('token');
    if (!token) {
        window.location.href = redirectTo;
        throw new Error('Not logged in');
    }
    return token;
}

// Get user role from token (assumes token is valid)
async function getUserRole() {
    try {
        const token = localStorage.getItem('token');
        if (!token) return null;
        const data = await apiCall('/me', 'GET', null, token); // Assumes /me endpoint returns user info
        return data.role;
    } catch (err) {
        return null;
    }
}