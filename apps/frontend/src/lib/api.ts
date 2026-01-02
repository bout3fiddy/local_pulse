/**
 * API client wrapper for making authenticated requests.
 *
 * Provides a simple interface for making API calls with automatic
 * error handling and JSON parsing.
 */

interface RequestOptions {
  headers?: Record<string, string>;
  params?: Record<string, string>;
}

interface ApiError extends Error {
  status: number;
  detail?: string;
}

function createApiError(status: number, message: string, detail?: string): ApiError {
  const error = new Error(message) as ApiError;
  error.status = status;
  error.detail = detail;
  return error;
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail: string | undefined;
    try {
      const errorData = await response.json();
      detail = errorData.detail || errorData.message || errorData.error;
    } catch {
      // Response body not JSON
    }
    throw createApiError(
      response.status,
      detail || `Request failed with status ${response.status}`,
      detail
    );
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

export const api = {
  /**
   * Make a GET request to the API.
   *
   * @param path - API path (will be prefixed with /api)
   * @param options - Request options including headers and query params
   * @returns Parsed JSON response
   */
  async get<T>(path: string, options?: RequestOptions): Promise<T> {
    const url = new URL(path.startsWith('/api') ? path : `/api${path}`, window.location.origin);

    if (options?.params) {
      Object.entries(options.params).forEach(([key, value]) => {
        url.searchParams.append(key, value);
      });
    }

    const response = await fetch(url.toString(), {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
        ...options?.headers,
      },
    });

    return handleResponse<T>(response);
  },

  /**
   * Make a POST request to the API.
   *
   * @param path - API path (will be prefixed with /api)
   * @param body - Request body (will be JSON-stringified)
   * @param options - Request options including headers
   * @returns Parsed JSON response
   */
  async post<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    const url = path.startsWith('/api') ? path : `/api${path}`;

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...options?.headers,
      },
      body: body ? JSON.stringify(body) : undefined,
    });

    return handleResponse<T>(response);
  },

  /**
   * Make a PUT request to the API.
   *
   * @param path - API path (will be prefixed with /api)
   * @param body - Request body (will be JSON-stringified)
   * @param options - Request options including headers
   * @returns Parsed JSON response
   */
  async put<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    const url = path.startsWith('/api') ? path : `/api${path}`;

    const response = await fetch(url, {
      method: 'PUT',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...options?.headers,
      },
      body: body ? JSON.stringify(body) : undefined,
    });

    return handleResponse<T>(response);
  },

  /**
   * Make a PATCH request to the API.
   *
   * @param path - API path (will be prefixed with /api)
   * @param body - Request body (will be JSON-stringified)
   * @param options - Request options including headers
   * @returns Parsed JSON response
   */
  async patch<T>(path: string, body?: unknown, options?: RequestOptions): Promise<T> {
    const url = path.startsWith('/api') ? path : `/api${path}`;

    const response = await fetch(url, {
      method: 'PATCH',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...options?.headers,
      },
      body: body ? JSON.stringify(body) : undefined,
    });

    return handleResponse<T>(response);
  },

  /**
   * Make a DELETE request to the API.
   *
   * @param path - API path (will be prefixed with /api)
   * @param options - Request options including headers
   * @returns Parsed JSON response
   */
  async delete<T>(path: string, options?: RequestOptions): Promise<T> {
    const url = path.startsWith('/api') ? path : `/api${path}`;

    const response = await fetch(url, {
      method: 'DELETE',
      headers: {
        'Accept': 'application/json',
        ...options?.headers,
      },
    });

    return handleResponse<T>(response);
  },

  /**
   * Upload a file using multipart/form-data.
   *
   * @param path - API path (will be prefixed with /api)
   * @param formData - FormData object containing the file
   * @param options - Request options including headers (Content-Type will be set automatically)
   * @returns Parsed JSON response
   */
  async upload<T>(path: string, formData: FormData, options?: RequestOptions): Promise<T> {
    const url = path.startsWith('/api') ? path : `/api${path}`;

    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Accept': 'application/json',
        // Don't set Content-Type - browser will set it with boundary for multipart
        ...options?.headers,
      },
      body: formData,
    });

    return handleResponse<T>(response);
  },
};

export {
  fetchEvents,
  searchEvents,
  trackSearchTelemetry,
  fetchEventDetail,
  fetchFilterOptions,
  checkCanEdit,
  savePulseScript,
  fetchUserPosters,
  type SearchTelemetryRequest,
  type CanEditResponse,
  type SavePulseScriptResponse,
  type UserPoster,
} from './api/events';
