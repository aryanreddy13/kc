const DEFAULT_BASE_URL = "http://127.0.0.1:8000/api/v1";

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return (configured && configured.trim() ? configured.trim() : DEFAULT_BASE_URL).replace(
    /\/+$/,
    ""
  );
}

export class ApiError extends Error {
  status: number;
  isUnauthorized: boolean;
  isForbidden: boolean;
  isNetworkError: boolean;

  constructor(
    message: string,
    options: {
      status: number;
      isNetworkError?: boolean;
    }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.isUnauthorized = options.status === 401;
    this.isForbidden = options.status === 403;
    this.isNetworkError = Boolean(options.isNetworkError);
  }
}

type TokenGetter = () => string | null;
type UnauthorizedHandler = () => void;

let tokenGetter: TokenGetter = () => null;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function configureApiAuth(
  getToken: TokenGetter,
  onUnauthorized?: UnauthorizedHandler
): void {
  tokenGetter = getToken;
  unauthorizedHandler = onUnauthorized ?? null;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const url = `${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const token = tokenGetter();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(url, { ...init, headers });
  } catch (err) {
    const msg =
      err instanceof Error ? err.message : "Network connection failed.";
    throw new ApiError(`Network error: ${msg}`, {
      status: 0,
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // ignore non-JSON error bodies
    }

    if (response.status === 401 && unauthorizedHandler) {
      unauthorizedHandler();
    }

    throw new ApiError(detail, { status: response.status });
  }

  return (await response.json()) as T;
}
