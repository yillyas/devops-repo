/**
 * Summary builder and reporter for OpsLedger k6 runs.
 *
 * Responsibilities:
 * - Build a full archive summary (including git_sha, replicas, db_pool_size,
 *   and dropped_iterations) for local JSON output outside the repo.
 * - Shape the `POST /load-tests` payload strictly to `LoadTestCreate`
 *   (`run_id`, `deployment_id`, `scenario`, `achieved_rps`, `p95_ms`,
 *   `error_pct`, `duration_s`, `result`) so FastAPI returns 201.
 */
import http from "k6/http";
import { textSummary } from "https://jslib.k6.io/k6-summary/0.0.4/index.js";

export function deriveResult(data) {
  const metrics = data.metrics || {};
  const p95Ms = metrics.http_req_duration?.values?.["p(95)"] ?? 0;
  const errorRate = metrics.http_req_failed?.values?.rate ?? 0;
  const dropped = metrics.dropped_iterations?.values?.count ?? 0;

  if (errorRate >= 0.05 || dropped > 0) {
    return "failed";
  }
  if (p95Ms >= 300 || errorRate >= 0.01) {
    return "degraded";
  }
  return "passed";
}

export function buildArchiveSummary(data, env) {
  const metrics = data.metrics || {};
  const totalReqs = metrics.http_reqs?.values?.count ?? 0;
  const achievedRps = metrics.http_reqs?.values?.rate ?? 0;
  const p95Ms = metrics.http_req_duration?.values?.["p(95)"] ?? 0;
  const p99Ms = metrics.http_req_duration?.values?.["p(99)"] ?? 0;
  const errorRate = metrics.http_req_failed?.values?.rate ?? 0;
  const dropped = metrics.dropped_iterations?.values?.count ?? 0;
  const durationMs = data.state?.testRunDurationMs ?? 1000;

  return {
    run_id: env.RUN_ID,
    git_sha: env.GIT_SHA || "unknown",
    scenario: env.SCENARIO || "baseline",
    target_url: env.BASE_URL,
    deployment_id: Number(env.DEPLOYMENT_ID || 1),
    replicas: Number(env.REPLICAS || 0),
    db_pool_size: Number(env.DB_POOL_SIZE || 0),
    total_requests: totalReqs,
    achieved_rps: Number(achievedRps.toFixed(2)),
    p95_ms: Number(p95Ms.toFixed(2)),
    p99_ms: Number(p99Ms.toFixed(2)),
    error_pct: Number((errorRate * 100).toFixed(3)),
    duration_s: Number(Math.max(durationMs / 1000, 0.001).toFixed(2)),
    dropped_iterations: dropped,
    result: deriveResult(data),
    recorded_at: new Date().toISOString(),
  };
}

export function buildApiPayload(archive) {
  return {
    run_id: archive.run_id,
    deployment_id: archive.deployment_id,
    scenario: archive.scenario,
    achieved_rps: archive.achieved_rps,
    p95_ms: archive.p95_ms,
    error_pct: archive.error_pct,
    duration_s: archive.duration_s,
    result: archive.result,
  };
}

export function emitSummary(data, env) {
  const archive = buildArchiveSummary(data, env);
  const outputs = {
    stdout: textSummary(data, { indent: " ", enableColors: false }),
  };

  if (env.SUMMARY_OUT) {
    outputs[env.SUMMARY_OUT] = JSON.stringify(archive, null, 2);
  }

  if (env.POST_SUMMARY === "true" && env.BASE_URL) {
    const payload = buildApiPayload(archive);
    const res = http.post(`${env.BASE_URL}/load-tests`, JSON.stringify(payload), {
      headers: { "Content-Type": "application/json" },
      timeout: "10s",
    });
    if (res.status !== 201 && (res.status < 200 || res.status >= 300)) {
      console.error(`POST /load-tests failed: ${res.status} ${res.body}`);
    }
  }

  return outputs;
}