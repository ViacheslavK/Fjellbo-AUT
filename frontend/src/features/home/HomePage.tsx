import { HealthBanner } from "../../components/HealthBanner";

export function HomePage() {
  return (
    <section aria-labelledby="home-heading" className="space-y-6">
      <div className="space-y-2">
        <h1 id="home-heading" className="text-3xl font-bold tracking-tight text-stone-900">
          Welcome to Fjellbo
        </h1>
        <p className="max-w-2xl text-stone-600">
          Fictional Scandinavian cabin-rental marketplace — Phase 0 foundation shell.
        </p>
      </div>
      <HealthBanner />
    </section>
  );
}
