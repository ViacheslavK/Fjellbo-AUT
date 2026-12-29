import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { addFavourite, fetchFavourites, fetchMe, removeFavourite } from "../../api/auth";
import { fetchSuggestions, searchCabins } from "../../api/cabins";
import { formatEur } from "../../api/client";
import { RegionMap } from "../../components/RegionMap";

const AMENITY_OPTIONS = [
  { id: "wifi", label: "Wi-Fi" },
  { id: "sauna", label: "Sauna" },
  { id: "fireplace", label: "Fireplace" },
  { id: "hot_tub", label: "Hot tub" },
  { id: "lake_view", label: "Lake view" },
  { id: "mountain_view", label: "Mountain view" },
  { id: "ev_charger", label: "EV charger" },
  { id: "ski_in_out", label: "Ski-in/out" },
];

const CABIN_TYPES = [
  { id: "", label: "Any type" },
  { id: "mountain", label: "Mountain cabin" },
  { id: "fjord", label: "Fjord cabin" },
  { id: "forest", label: "Forest cabin" },
  { id: "coastal", label: "Coastal cabin" },
];

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [showSuggestions, setShowSuggestions] = useState(false);
  const filterDrawerRef = useRef<HTMLDialogElement>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();

  // Read filters from URL (BR-SRC-01: survives reload and back).
  const q = searchParams.get("q") ?? "";
  const region = searchParams.get("region") ?? "";
  const checkIn = searchParams.get("check_in") ?? "";
  const checkOut = searchParams.get("check_out") ?? "";
  const guests = searchParams.get("guests") ?? "";
  const minPrice = searchParams.get("min_price") ?? "";
  const maxPrice = searchParams.get("max_price") ?? "";
  const cabinType = searchParams.get("cabin_type") ?? "";
  const amenitiesParam = searchParams.get("amenities") ?? "";
  const selectedAmenities = amenitiesParam ? amenitiesParam.split(",").filter(Boolean) : [];
  const instantBook = searchParams.get("instant_book") === "true";
  const petsAllowed = searchParams.get("pets_allowed") === "true";
  const sort = searchParams.get("sort") ?? "recommended";

  const updateParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(searchParams);
    if (!value) {
      next.delete(key);
    } else {
      next.set(key, value);
    }
    setSearchParams(next);
  };

  const toggleAmenity = (amenityId: string) => {
    const set = new Set(selectedAmenities);
    if (set.has(amenityId)) {
      set.delete(amenityId);
    } else {
      set.add(amenityId);
    }
    const joined = Array.from(set).sort().join(",");
    updateParam("amenities", joined || null);
  };

  const clearFilters = () => setSearchParams(new URLSearchParams());

  const { data: user } = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    retry: false,
  });

  const { data: favouriteIds = [] } = useQuery({
    queryKey: ["favourites"],
    queryFn: fetchFavourites,
    enabled: Boolean(user),
    retry: false,
  });

  const toggleFavMutation = useMutation({
    mutationFn: async ({ cabinId, isFav }: { cabinId: number; isFav: boolean }) =>
      isFav ? removeFavourite(cabinId) : addFavourite(cabinId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["favourites"] });
    },
  });

  const { data: suggestions = [] } = useQuery({
    queryKey: ["suggestions", q],
    queryFn: () => fetchSuggestions(q),
    enabled: showSuggestions,
  });

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["cabins", searchParams.toString()],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const p = new URLSearchParams(searchParams);
      p.set("offset", String(pageParam));
      p.set("limit", "12");
      return searchCabins(p);
    },
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
  });

  // BR-SRC-04: Infinite scroll observer (12 items per page).
  useEffect(() => {
    const node = sentinelRef.current;
    if (!node || !hasNextPage || isFetchingNextPage) return;
    if (typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          void fetchNextPage();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  const allItems = data?.pages.flatMap((page) => page.items) ?? [];
  const totalCount = data?.pages[0]?.total_count ?? 0;

  const filterControls = (
    <div className="space-y-4">
      <div className="relative">
        <label htmlFor="filter-q" className="block text-sm font-medium text-stone-800">
          Destination
        </label>
        <input
          id="filter-q"
          name="q"
          type="search"
          role="combobox"
          aria-expanded={showSuggestions && suggestions.length > 0}
          aria-controls="destination-suggestions"
          aria-autocomplete="list"
          value={q}
          onFocus={() => setShowSuggestions(true)}
          onBlur={() => window.setTimeout(() => setShowSuggestions(false), 150)}
          onChange={(e) => updateParam("q", e.target.value || null)}
          placeholder="Region, town, or cabin name"
          className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-3 py-2 text-base"
        />
        {showSuggestions && suggestions.length > 0 && (
          <ul
            id="destination-suggestions"
            role="listbox"
            className="absolute z-20 mt-1 max-h-48 w-full overflow-auto rounded-md border border-stone-300 bg-white shadow-lg"
          >
            {suggestions.map((item) => (
              <li key={item} role="option" aria-selected={q === item}>
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    updateParam("q", item);
                    setShowSuggestions(false);
                  }}
                  className="w-full px-3 py-2 text-left text-sm hover:bg-teal-50"
                >
                  {item}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="filter-checkin" className="block text-sm font-medium text-stone-800">
            Check-in
          </label>
          <input
            id="filter-checkin"
            type="date"
            value={checkIn}
            onChange={(e) => updateParam("check_in", e.target.value || null)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-2.5 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="filter-checkout" className="block text-sm font-medium text-stone-800">
            Check-out
          </label>
          <input
            id="filter-checkout"
            type="date"
            value={checkOut}
            onChange={(e) => updateParam("check_out", e.target.value || null)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-2.5 py-2 text-sm"
          />
        </div>
      </div>

      <div>
        <label htmlFor="filter-guests" className="block text-sm font-medium text-stone-800">
          Guests
        </label>
        <input
          id="filter-guests"
          type="number"
          min={1}
          max={12}
          value={guests}
          onChange={(e) => updateParam("guests", e.target.value || null)}
          placeholder="Any"
          className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-3 py-2 text-base"
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="filter-min-price" className="block text-sm font-medium text-stone-800">
            Min €/night
          </label>
          <input
            id="filter-min-price"
            type="number"
            min={20}
            max={2000}
            value={minPrice ? String(Math.round(Number(minPrice) / 100)) : ""}
            onChange={(e) =>
              updateParam("min_price", e.target.value ? String(Number(e.target.value) * 100) : null)
            }
            placeholder="20"
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-2.5 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="filter-max-price" className="block text-sm font-medium text-stone-800">
            Max €/night
          </label>
          <input
            id="filter-max-price"
            type="number"
            min={20}
            max={2000}
            value={maxPrice ? String(Math.round(Number(maxPrice) / 100)) : ""}
            onChange={(e) =>
              updateParam("max_price", e.target.value ? String(Number(e.target.value) * 100) : null)
            }
            placeholder="2000"
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-2.5 py-2 text-sm"
          />
        </div>
      </div>

      <div>
        <label htmlFor="filter-type" className="block text-sm font-medium text-stone-800">
          Cabin type
        </label>
        <select
          id="filter-type"
          value={cabinType}
          onChange={(e) => updateParam("cabin_type", e.target.value || null)}
          className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 bg-white px-3 py-2 text-sm"
        >
          {CABIN_TYPES.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-stone-800">Booking options</legend>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={instantBook}
            onChange={(e) => updateParam("instant_book", e.target.checked ? "true" : null)}
            className="h-4 w-4 accent-teal-700"
          />
          Instant book only
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={petsAllowed}
            onChange={(e) => updateParam("pets_allowed", e.target.checked ? "true" : null)}
            className="h-4 w-4 accent-teal-700"
          />
          Pets allowed
        </label>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-stone-800">Amenities (all must match)</legend>
        <div className="grid grid-cols-2 gap-2">
          {AMENITY_OPTIONS.map((a) => (
            <label key={a.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={selectedAmenities.includes(a.id)}
                onChange={() => toggleAmenity(a.id)}
                className="h-4 w-4 accent-teal-700"
              />
              {a.label}
            </label>
          ))}
        </div>
      </fieldset>

      <RegionMap
        selectedRegion={region}
        onSelectRegion={(r) => updateParam("region", r || null)}
      />

      <button
        type="button"
        onClick={clearFilters}
        className="min-h-[44px] w-full rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-800 hover:bg-stone-100"
      >
        Clear filters
      </button>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
            Scandinavian cabins
          </h1>
          <p className="mt-1 text-sm text-stone-600" role="status">
            {isLoading ? "Searching cabins..." : `${totalCount} cabin(s) found`}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => filterDrawerRef.current?.showModal()}
            className="min-h-[44px] rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-800 lg:hidden"
          >
            Filters
          </button>

          <label htmlFor="sort-select" className="text-sm font-medium text-stone-700">
            Sort
          </label>
          <select
            id="sort-select"
            value={sort}
            onChange={(e) => updateParam("sort", e.target.value)}
            className="min-h-[44px] rounded-md border border-stone-400 bg-white px-3 py-2 text-sm"
          >
            <option value="recommended">Recommended</option>
            <option value="price_asc">Price: low to high</option>
            <option value="price_desc">Price: high to low</option>
            <option value="rating">Top rated</option>
          </select>
        </div>
      </div>

      {/* Mobile filter drawer (BR-UI-01) */}
      <dialog
        ref={filterDrawerRef}
        aria-labelledby="filter-drawer-title"
        className="m-0 h-full max-h-full w-80 max-w-[90vw] overflow-y-auto bg-white p-5 shadow-xl"
      >
        <div className="mb-4 flex items-center justify-between border-b border-stone-200 pb-3">
          <h1 id="filter-drawer-title" className="text-lg font-bold">
            Search filters
          </h1>
          <button
            type="button"
            onClick={() => filterDrawerRef.current?.close()}
            className="min-h-[44px] rounded border border-stone-300 px-3 py-1 text-sm font-medium"
          >
            Done
          </button>
        </div>
        <search>{filterControls}</search>
      </dialog>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[280px_1fr]">
        <aside className="hidden lg:block">
          <search aria-label="Cabin search filters" className="rounded-lg border border-stone-200 bg-white p-4">
            {filterControls}
          </search>
        </aside>

        <section aria-label="Search results" className="space-y-4">
          {isError && (
            <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-900">
              <p className="font-medium">
                {error instanceof Error ? error.message : "Could not load cabins."}
              </p>
              <button
                type="button"
                onClick={() => void refetch()}
                className="mt-2 min-h-[44px] rounded bg-red-700 px-4 py-2 text-white hover:bg-red-800"
              >
                Retry
              </button>
            </div>
          )}

          {!isLoading && !isError && allItems.length === 0 && (
            <div className="rounded-lg border border-stone-200 bg-white p-8 text-center">
              <p className="text-base font-medium text-stone-800">
                No cabins match your current filters.
              </p>
              <button
                type="button"
                onClick={clearFilters}
                className="mt-4 min-h-[44px] rounded-md bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
              >
                Clear filters
              </button>
            </div>
          )}

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {allItems.map((cabin) => {
              const isFav = favouriteIds.includes(cabin.id);
              const detailHref =
                checkIn && checkOut
                  ? `/cabins/${cabin.id}?check_in=${encodeURIComponent(checkIn)}&check_out=${encodeURIComponent(checkOut)}`
                  : `/cabins/${cabin.id}`;
              return (
                <article
                  key={cabin.id}
                  className="flex flex-col overflow-hidden rounded-lg border border-stone-200 bg-white shadow-xs transition hover:shadow-md"
                >
                  <div className="relative aspect-[16/10] bg-stone-200">
                    <img
                      src={cabin.cover_photo_url}
                      alt={cabin.title}
                      className="h-full w-full object-cover"
                    />
                    {user && (
                      <button
                        type="button"
                        aria-pressed={isFav}
                        aria-label={isFav ? `Remove ${cabin.title} from favourites` : `Save ${cabin.title} to favourites`}
                        onClick={() => toggleFavMutation.mutate({ cabinId: cabin.id, isFav })}
                        className="absolute right-2 top-2 min-h-[36px] min-w-[36px] rounded-full bg-white/90 px-2.5 py-1 text-sm font-semibold text-stone-900 shadow hover:bg-white"
                      >
                        {isFav ? "♥" : "♡"}
                      </button>
                    )}
                  </div>

                  <div className="flex flex-1 flex-col justify-between p-4">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <h2 className="text-base font-semibold text-stone-900">
                          <Link
                            to={detailHref}
                            className="hover:text-teal-800 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                          >
                            {cabin.title}
                          </Link>
                        </h2>
                        <span className="shrink-0 rounded bg-stone-100 px-2 py-0.5 text-xs font-semibold text-stone-800">
                          {cabin.rating !== null ? `★ ${cabin.rating.toFixed(1)}` : "New"}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-stone-600">
                        {cabin.municipality}, {cabin.region} · up to {cabin.max_guests} guests
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {cabin.instant_book && (
                          <span className="rounded bg-teal-50 px-2 py-0.5 text-xs font-medium text-teal-800">
                            Instant book
                          </span>
                        )}
                        {cabin.pets_allowed && (
                          <span className="rounded bg-stone-100 px-2 py-0.5 text-xs text-stone-700">
                            Pets ok
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="mt-4 flex items-baseline justify-between border-t border-stone-100 pt-3">
                      {cabin.stay_total_cents !== null ? (
                        <p className="text-sm font-bold text-stone-900">
                          {formatEur(cabin.stay_total_cents)}{" "}
                          <span className="font-normal text-stone-600">total</span>
                        </p>
                      ) : (
                        <p className="text-sm font-bold text-stone-900">
                          {formatEur(cabin.base_price_cents)}{" "}
                          <span className="font-normal text-stone-600">/ night</span>
                        </p>
                      )}
                      <Link
                        to={detailHref}
                        className="text-sm font-semibold text-teal-800 hover:underline"
                      >
                        View cabin
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>

          <div ref={sentinelRef} className="py-4 text-center">
            {hasNextPage && (
              <button
                type="button"
                disabled={isFetchingNextPage}
                onClick={() => void fetchNextPage()}
                className="min-h-[44px] rounded-md border border-stone-300 bg-white px-5 py-2 text-sm font-medium text-stone-800 hover:bg-stone-100 disabled:opacity-50"
              >
                {isFetchingNextPage ? "Loading more..." : "Load more cabins"}
              </button>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
