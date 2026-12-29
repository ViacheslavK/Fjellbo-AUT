import { useEffect, useRef } from "react";

export interface FieldErrorItem {
  fieldId?: string;
  label: string;
  message: string;
}

interface FormErrorSummaryProps {
  title?: string;
  errors: FieldErrorItem[];
  requestId?: string;
}

/** BR-UI-06: Linked error summary that moves keyboard focus to itself on failed submission. */
export function FormErrorSummary({
  title = "Please fix the following errors",
  errors,
  requestId,
}: FormErrorSummaryProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (errors.length > 0) {
      ref.current?.focus();
    }
  }, [errors]);

  if (errors.length === 0) {
    return null;
  }

  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="alert"
      aria-live="assertive"
      className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700"
    >
      <h2 className="font-semibold">{title}</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {errors.map((err, idx) => (
          <li key={`${err.fieldId ?? "err"}-${idx}`}>
            {err.fieldId ? (
              <a href={`#${err.fieldId}`} className="underline hover:text-red-700">
                <strong>{err.label}:</strong> {err.message}
              </a>
            ) : (
              <span>{err.message}</span>
            )}
          </li>
        ))}
      </ul>
      {requestId && (
        <p className="mt-2 text-xs text-red-700">Reference ID: {requestId}</p>
      )}
    </div>
  );
}
