/**
 * Mixed-workload k6 scenario for OpsLedger (baseline, spike, and soak profiles).
 *
 * Default traffic mix (weighted per iteration; overrideable via env vars):
 * - 50% GET /deployments (paginated response; scoped via run_id query param)
 * - 20% GET /services
 * - 15% POST /deployments (DeploymentCreate schema)
 * -  2% POST /incidents (IncidentCreate schema; INCIDENT_CREATE_RATE)
 * -  3% POST /incidents -> PATCH /incidents/{id} (INCIDENT_RESOLVE_RATE)
 * - remaining share folds into GET /deployments (or stays explicit via env)
 */
import http from "k6/http";
import { check } from "k6";
import { baseHeaders, seedServices, withRunTags, extractId } from "../lib/client.js";
import { emitSummary } from "../lib/summary.js";

const BASE_URL = __ENV.BASE_URL || "http://opsledger.dev.internal:8080";
const RUN_ID = __ENV.RUN_ID || `local-${Date.now()}`;
const SCENARIO = __ENV.SCENARIO || "baseline";
const GIT_SHA = __ENV.GIT_SHA || "deadbeef";
const ENVIRONMENT = __ENV.ENVIRONMENT || "dev";
const SOAK_DURATION = __ENV.SOAK_DURATION || "60m";

function parseRate(raw, fallback) {
  if (raw === undefined || raw === "") return fallback;
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : fallback;
}

const DEPLOYMENTS_LIST_RATE = parseRate(__ENV.DEPLOYMENTS_LIST_RATE, 0.50);
const SERVICES_LIST_RATE = parseRate(__ENV.SERVICES_LIST_RATE, 0.20);
const DEPLOYMENTS_CREATE_RATE = parseRate(__ENV.DEPLOYMENTS_CREATE_RATE, 0.15);
const INCIDENT_CREATE_RATE = parseRate(__ENV.INCIDENT_CREATE_RATE, 0.02);
const INCIDENT_RESOLVE_RATE = parseRate(__ENV.INCIDENT_RESOLVE_RATE, 0.03);

const PROFILES = {
  baseline: {
    executor: "ramping-arrival-rate",
    startRate: 10,
    timeUnit: "1s",
    preAllocatedVUs: 25,
    maxVUs: 150,
    stages: [
      { target: 10, duration: "1m" },
      { target: 50, duration: "3m" },
      { target: 50, duration: "2m" },
    ],
  },
  spike: {
    executor: "ramping-arrival-rate",
    startRate: 10,
    timeUnit: "1s",
    preAllocatedVUs: 50,
    maxVUs: 400,
    stages: [
      { target: 10, duration: "30s" },
      { target: 200, duration: "30s" },
      { target: 300, duration: "2m" },
      { target: 50, duration: "1m" },
    ],
  },
  soak: {
    executor: "constant-arrival-rate",
    rate: 30,
    timeUnit: "1s",
    duration: SOAK_DURATION,
    preAllocatedVUs: 30,
    maxVUs: 150,
  },
  smoke: {
    executor: "constant-arrival-rate",
    rate: 5,
    timeUnit: "1s",
    duration: "15s",
    preAllocatedVUs: 5,
    maxVUs: 25,
  },
};

export const options = {
  scenarios: {
    workload: PROFILES[SCENARIO] || PROFILES.baseline,
  },
  thresholds: {
    "http_req_duration{scenario:workload}": ["p(95)<300"],
    http_req_failed: ["rate<0.01"],
    dropped_iterations: ["count==0"],
  },
};

export function setup() {
  const services = seedServices(BASE_URL, RUN_ID, ENVIRONMENT, 5);
  const deploymentsByService = {};
  let fallbackDeploymentId = 1;

  const targets = services.length > 0 ? services : [{ id: 1 }];
  for (const svc of targets) {
    const depRes = http.post(
      `${BASE_URL}/deployments`,
      JSON.stringify({
        service_id: svc.id,
        version: `run-${RUN_ID.slice(-12)}`,
        git_sha: GIT_SHA,
        status: "succeeded",
        duration_ms: 0,
      }),
      withRunTags({ headers: baseHeaders() }, "setup", "create_run_deployment", RUN_ID)
    );
    const depId = extractId(depRes);
    if (depId) {
      let depServiceId = svc.id;
      try {
        depServiceId = depRes.json()?.service_id ?? svc.id;
      } catch (_) {
        depServiceId = svc.id;
      }
      deploymentsByService[depServiceId] = depId;
      fallbackDeploymentId = depId;
    }
  }

  return { services, deploymentsByService, fallbackDeploymentId };
}

export default function (data) {
  const roll = Math.random();
  const services = data.services || [];
  const svc = services.length > 0 ? services[Math.floor(Math.random() * services.length)] : null;
  const serviceId = svc?.id ?? 1;
  const deploymentId = data.deploymentsByService?.[serviceId] ?? data.fallbackDeploymentId ?? 1;

  const t1 = DEPLOYMENTS_LIST_RATE;
  const t2 = t1 + SERVICES_LIST_RATE;
  const t3 = t2 + DEPLOYMENTS_CREATE_RATE;
  const t4 = t3 + INCIDENT_CREATE_RATE;
  const t5 = t4 + INCIDENT_RESOLVE_RATE;

  if (roll < t1 || t5 === 0) {
    const res = http.get(
      `${BASE_URL}/deployments?limit=25&offset=0&run_id=${encodeURIComponent(RUN_ID)}`,
      withRunTags({ headers: baseHeaders() }, SCENARIO, "deployments_list", RUN_ID)
    );
    check(res, { "deployments list 200": (r) => r.status === 200 });
  } else if (roll < t2) {
    const res = http.get(
      `${BASE_URL}/services`,
      withRunTags({ headers: baseHeaders() }, SCENARIO, "services_list", RUN_ID)
    );
    check(res, { "services list 200": (r) => r.status === 200 });
  } else if (roll < t3) {
    const payload = JSON.stringify({
      service_id: serviceId,
      version: `v${__ITER % 100}`,
      git_sha: GIT_SHA,
      status: "succeeded",
      duration_ms: 120,
    });
    const res = http.post(
      `${BASE_URL}/deployments`,
      payload,
      withRunTags({ headers: baseHeaders() }, SCENARIO, "deployments_create", RUN_ID)
    );
    check(res, { "deployment create 201": (r) => r.status === 201 });
  } else if (roll < t4) {
    const payload = JSON.stringify({
      service_id: serviceId,
      deployment_id: deploymentId,
      severity: "sev3",
      description: `k6-incident run=${RUN_ID} vu=${__VU} iter=${__ITER}`,
    });
    const res = http.post(
      `${BASE_URL}/incidents`,
      payload,
      withRunTags({ headers: baseHeaders() }, SCENARIO, "incidents_create", RUN_ID)
    );
    check(res, { "incident create 201": (r) => r.status === 201 });
  } else if (roll < t5) {
    const createRes = http.post(
      `${BASE_URL}/incidents`,
      JSON.stringify({
        service_id: serviceId,
        deployment_id: deploymentId,
        severity: "sev4",
        description: `k6-resolve run=${RUN_ID} vu=${__VU} iter=${__ITER}`,
      }),
      withRunTags({ headers: baseHeaders() }, SCENARIO, "incidents_create_for_resolve", RUN_ID)
    );
    const incidentId = extractId(createRes);
    if (incidentId) {
      const resolveRes = http.patch(
        `${BASE_URL}/incidents/${incidentId}`,
        JSON.stringify({
          status: "resolved",
          description: `resolved by run=${RUN_ID}`,
        }),
        withRunTags({ headers: baseHeaders() }, SCENARIO, "incidents_resolve", RUN_ID)
      );
      check(resolveRes, { "incident resolve 200": (r) => r.status === 200 });
    }
  } else {
    const res = http.get(
      `${BASE_URL}/deployments?limit=25&offset=0&run_id=${encodeURIComponent(RUN_ID)}`,
      withRunTags({ headers: baseHeaders() }, SCENARIO, "deployments_list", RUN_ID)
    );
    check(res, { "deployments list 200": (r) => r.status === 200 });
  }
}

export function handleSummary(data) {
  return emitSummary(data, __ENV);
}