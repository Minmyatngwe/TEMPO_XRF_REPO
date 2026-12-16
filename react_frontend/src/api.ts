/** Transport foundation only. Wire verified public FastAPI routes here once the
 * branch's OpenAPI schema and authentication flow have been inspected.
 * Do not put an internal API key or signing secret into browser code.
 */
export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(`API request failed (${status})`);
  }
}
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!path.startsWith('/') || path.startsWith('//') || path.includes('\\')) throw new Error('Use a same-origin API path.');
  const headers=new Headers(init.headers);
  headers.set('Accept','application/json');
  const response=await fetch(path,{...init,headers,credentials:'same-origin',redirect:'error'});
  const contentType=response.headers.get('content-type')||'';
  const data=response.status===204?undefined:contentType.includes('application/json')?await response.json():await response.text();
  if(!response.ok) throw new ApiError(response.status,data);
  return data as T;
}
