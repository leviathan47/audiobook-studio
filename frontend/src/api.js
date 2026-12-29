export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.status = status
  }
}

async function send(path, options = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new ApiError("Sonora isn't answering. Check that its window is still open.")
  }
  if (response.status === 204) return null
  const isJson = response.headers.get('content-type')?.includes('json')
  if (response.ok) return isJson ? response.json() : response.blob()
  const body = isJson ? await response.json().catch(() => null) : null
  if (!body && [500, 502, 503, 504].includes(response.status)) {
    // The development server answers like this while Python is stopped.
    throw new ApiError("Sonora isn't answering. Check that its window is still open.")
  }
  throw new ApiError(body?.detail || `Something went wrong (code ${response.status}).`, response.status)
}

const withBody = (method) => (path, body, options) =>
  send(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
    ...options,
  })

function upload(method, path, file, fields = {}) {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(fields)) form.append(key, value)
  return send(path, { method, body: form })
}

export const api = {
  get: (path) => send(path),
  post: withBody('POST'),
  patch: withBody('PATCH'),
  put: withBody('PUT'),
  delete: (path) => send(path, { method: 'DELETE' }),
  upload,
}
