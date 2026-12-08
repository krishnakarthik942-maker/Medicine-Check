const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export async function apiRequest(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint}`;
  const timeoutMs = options.timeoutMs || (options.body instanceof FormData ? 30000 : 15000);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...options.headers,
      },
    });

    if (!response.ok) {
      let errorDetail = `Server error (${response.status})`;
      try {
        const data = await response.json();
        errorDetail = data.detail || errorDetail;
      } catch {
        // non-JSON response
      }
      throw new Error(errorDetail);
    }

    return await response.json();
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error('Request timed out. The server took too long to respond. Please try again.');
    }
    if (err instanceof TypeError || (err.message && err.message.toLowerCase().includes('failed to fetch'))) {
      throw new Error(
        `Backend unavailable: Could not connect to ${API_BASE_URL}. Please ensure the backend server is running.`
      );
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export { API_BASE_URL };
