export const API_URL = import.meta.env.VITE_API_URL;

export async function callBackend(method, address, password, data) {
  const options = { method: method, headers: {}, signal: AbortSignal.timeout(15000) };
  if (method !== "GET") {
    options.headers["X-Password"] = password;
  }
  if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  let response;
  let result;
  try {
    response = await fetch(API_URL + address, options);
    result = await response.json();
  } catch (error) {
    throw new Error("Server neodpovídá.");
  }
  if (!response.ok) {
    throw new Error(result.error);
  }
  return result;
}
