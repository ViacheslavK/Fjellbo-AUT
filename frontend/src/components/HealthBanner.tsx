import { useQuery } from "@tanstack/react-query";
import { fetchHealth } from "../api/health";

export function HealthBanner() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
  });

  if (isLoading) {
    return (
      <p role="status" className="text-sm text-stone-600">
        Checking backend status...
      </p>
    );
  }

  if (isError) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return (
      <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-800">
        <p className="font-medium">Backend unreachable: {message}</p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="mt-2 rounded bg-red-700 px-3 py-1.5 text-white hover:bg-red-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!data) {
    return null;
  }

  return (
    <dl className="grid grid-cols-1 gap-3 rounded-lg border border-stone-200 bg-white p-4 sm:grid-cols-3">
      <div>
        <dt className="text-xs font-medium uppercase tracking-wide text-stone-500">Status</dt>
        <dd className="mt-1 text-base font-semibold text-emerald-700">{data.status}</dd>
      </div>
      <div>
        <dt className="text-xs font-medium uppercase tracking-wide text-stone-500">Version</dt>
        <dd className="mt-1 text-base font-semibold text-stone-900">{data.version}</dd>
      </div>
      <div>
        <dt className="text-xs font-medium uppercase tracking-wide text-stone-500">Database</dt>
        <dd className="mt-1 text-base font-semibold text-stone-900">{data.db_engine}</dd>
      </div>
    </dl>
  );
}
