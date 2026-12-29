interface RegionMapProps {
  selectedRegion: string;
  onSelectRegion: (region: string) => void;
}

const REGION_SHAPES: Array<{
  name: string;
  path: string;
  labelX: number;
  labelY: number;
}> = [
  {
    name: "Troms og Finnmark",
    path: "M125 18 L188 14 L205 42 L162 66 L118 52 Z",
    labelX: 158,
    labelY: 42,
  },
  {
    name: "Nordland",
    path: "M96 58 L138 66 L124 128 L86 118 Z",
    labelX: 112,
    labelY: 96,
  },
  {
    name: "Trøndelag",
    path: "M74 122 L122 132 L114 176 L62 168 Z",
    labelX: 93,
    labelY: 154,
  },
  {
    name: "Innlandet",
    path: "M76 174 L126 180 L122 238 L78 232 Z",
    labelX: 101,
    labelY: 208,
  },
  {
    name: "Vestland",
    path: "M24 174 L74 174 L74 234 L30 228 Z",
    labelX: 49,
    labelY: 206,
  },
  {
    name: "Agder",
    path: "M42 236 L106 240 L94 278 L46 274 Z",
    labelX: 74,
    labelY: 260,
  },
];

/** Clickable static SVG map of Norwegian regions (Section 6 UI variety checklist). */
export function RegionMap({ selectedRegion, onSelectRegion }: RegionMapProps) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-3">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-stone-800">Regions map</h2>
        {selectedRegion && (
          <button
            type="button"
            onClick={() => onSelectRegion("")}
            className="text-xs font-medium text-teal-700 underline hover:text-teal-900"
          >
            All regions
          </button>
        )}
      </div>
      <svg
        viewBox="0 0 220 292"
        className="mx-auto h-56 w-auto"
        role="group"
        aria-label="Clickable map of Norwegian regions"
      >
        {REGION_SHAPES.map((r) => {
          const active = selectedRegion.toLowerCase() === r.name.toLowerCase();
          return (
            <g
              key={r.name}
              role="button"
              tabIndex={0}
              aria-pressed={active}
              aria-label={`Filter by ${r.name}`}
              onClick={() => onSelectRegion(active ? "" : r.name)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelectRegion(active ? "" : r.name);
                }
              }}
              className="cursor-pointer focus-visible:outline-2 focus-visible:outline-teal-700"
            >
              <path
                d={r.path}
                fill={active ? "#0f766e" : "#e7e5e4"}
                stroke="#57534e"
                strokeWidth={1.5}
              />
              <text
                x={r.labelX}
                y={r.labelY}
                textAnchor="middle"
                fontSize={8.5}
                fontWeight={600}
                fill={active ? "#ffffff" : "#1c1917"}
                pointerEvents="none"
              >
                {r.name.split(" ")[0]}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
