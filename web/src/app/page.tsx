export default async function Home() {
  const base = process.env.API_URL ?? "http://localhost:8000";
  let status = "unreachable";
  try {
    const res = await fetch(`${base}/health`);
    status = (await res.json()).status;
  } catch {}
  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-3xl font-semibold">Tailor</h1>
        <p className="mt-2 text-sm text-neutral-500">API: {status}</p>
      </div>
    </main>
  );
}
