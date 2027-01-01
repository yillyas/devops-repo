/**
 * Shared HTTP and seeding helpers for OpsLedger k6 load tests.
 *
 * Responsibilities:
 * - Provide standard JSON request headers.
 * - Attach consistent `scenario`, `endpoint`, and `run_id` tags for correlation.
 * - Idempotently seed baseline services matching `ServiceCreate` in schemas.py.
 * - Extract numeric resource IDs from JSON responses.
 */
import http from "k6/http";
import { check } from "k6";

export function baseHeaders() {
  return {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
}

export function withRunTags(params, scenario, endpoint, runId) {
  return Object.assign({}, params, {
    tags: Object.assign({}, params?.tags || {}, {
      scenario,
      endpoint,
      run_id: runId,
    }),
  });
}

export function seedServices(baseUrl, runId, environment = "dev", count = 5) {
  const res = http.get(
    `${baseUrl}/services`,
    withRunTags({ headers: baseHeaders() }, "setup", "list_services", runId)
  );
  let services = [];
  if (res.status === 200) {
    try {
      const body = res.json();
      services = Array.isArray(body) ? body : (body.items || body.services || []);
    } catch (_) {
      services = [];
    }
  }

  if (services.length >= count) {
    return services;
  }

  const created = [...services];
  for (let i = services.length; i < count; i++) {
    const payload = JSON.stringify({
      name: `svc-${runId}-${i}`,
      environment,
      owner: "platform-sre",
    });
    const postRes = http.post(
      `${baseUrl}/services`,
      payload,
      withRunTags({ headers: baseHeaders() }, "setup", "create_service", runId)
    );
    if (check(postRes, { "seed service 201": (r) => r.status === 201 })) {
      created.push(postRes.json());
    }
  }
  return created;
}

export function extractId(res) {
  try {
    const body = res.json();
    return body?.id ?? null;
  } catch (_) {
    return null;
  }
}