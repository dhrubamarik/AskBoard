export class ApiError extends Error {
  constructor(code, message, status) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

export async function request(method, url, body) {
  const options = {
    method,
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
    },
  };

  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : null;

  if (!response.ok) {
    const payload = data && data.error ? data.error : {};
    const error = new ApiError(
      payload.code || "request_failed",
      payload.message || "Something went wrong. Please try again.",
      response.status,
    );

    if (
      response.status === 401 &&
      !url.startsWith("/api/auth/")
    ) {
      window.location.assign("/login");
    }

    throw error;
  }

  return data;
}