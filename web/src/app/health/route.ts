// Liveness only, for the ALB target group. Deliberately touches no database, Redis, or filesystem:
// a liveness probe that fails when a dependency is down gets the task killed instead of reporting it.
// Dependency health is the API's `/health/ready`. No route segment config here; `dynamic` is not a
// supported option in this Next version, and `no-store` is what keeps the ALB from seeing a cached
// answer.
export async function GET() {
  return Response.json(
    { status: "ok" },
    { headers: { "Cache-Control": "no-store" } },
  );
}
