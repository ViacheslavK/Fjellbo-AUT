import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { fetchCsrfInfo, fetchMe, logout } from "../api/auth";

interface LayoutProps {
  children: ReactNode;
}

export function Layout({ children }: LayoutProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const drawerRef = useRef<HTMLDialogElement>(null);

  const { data: csrfInfo } = useQuery({
    queryKey: ["csrf-info"],
    queryFn: fetchCsrfInfo,
    staleTime: 300_000,
  });

  const { data: user } = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    retry: false,
  });

  const logoutMutation = useMutation({
    mutationFn: logout,
    onSuccess: async () => {
      queryClient.setQueryData(["me"], null);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      navigate("/");
    },
  });

  useEffect(() => {
    const dialog = drawerRef.current;
    if (!dialog) return;
    const onClose = () => {
      dialog.returnValue = "";
    };
    dialog.addEventListener("close", onClose);
    return () => dialog.removeEventListener("close", onClose);
  }, []);

  const openDrawer = () => drawerRef.current?.showModal();
  const closeDrawer = () => drawerRef.current?.close();

  const navLinks = (
    <>
      <Link
        to="/"
        onClick={closeDrawer}
        className="rounded px-2 py-1.5 text-sm font-medium text-stone-700 hover:bg-stone-100 hover:text-stone-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
      >
        Explore cabins
      </Link>
      {user ? (
        <>
          <Link
            to="/bookings"
            onClick={closeDrawer}
            className="rounded px-2 py-1.5 text-sm font-medium text-stone-700 hover:bg-stone-100 hover:text-stone-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            My bookings
          </Link>
          <span className="px-2 py-1 text-xs text-stone-600">
            {user.full_name || user.email}
            {!user.is_verified && (
              <span className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900">
                Unverified
              </span>
            )}
          </span>
          <button
            type="button"
            onClick={() => {
              closeDrawer();
              logoutMutation.mutate();
            }}
            className="rounded border border-stone-300 px-3 py-1.5 text-sm font-medium text-stone-800 hover:bg-stone-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Log out
          </button>
        </>
      ) : (
        <>
          <Link
            to="/login"
            onClick={closeDrawer}
            className="rounded px-3 py-1.5 text-sm font-medium text-stone-700 hover:bg-stone-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Log in
          </Link>
          <Link
            to="/register"
            onClick={closeDrawer}
            className="rounded bg-teal-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Register
          </Link>
        </>
      )}
      {csrfInfo?.testkit_enabled && (
        <Link
          to="/dev/mailbox"
          onClick={closeDrawer}
          className="rounded px-2 py-1.5 text-xs font-medium text-amber-800 underline hover:text-amber-950"
        >
          Dev mailbox
        </Link>
      )}
    </>
  );

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-teal-800 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <Link
            to="/"
            className="text-xl font-bold tracking-tight text-teal-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Fjellbo
          </Link>

          <nav aria-label="Primary navigation" className="hidden items-center gap-3 md:flex">
            {navLinks}
          </nav>

          <button
            type="button"
            onClick={openDrawer}
            aria-label="Open navigation menu"
            className="min-h-[44px] min-w-[44px] rounded border border-stone-300 px-3 py-2 text-sm font-medium text-stone-800 md:hidden focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Menu
          </button>
        </div>
      </header>

      <dialog
        ref={drawerRef}
        aria-labelledby="mobile-nav-title"
        className="m-0 ml-auto h-full max-h-full w-72 max-w-[85vw] bg-white p-5 shadow-xl"
      >
        <div className="flex items-center justify-between border-b border-stone-200 pb-3">
          <h1 id="mobile-nav-title" className="text-lg font-bold text-stone-900">
            Navigation
          </h1>
          <button
            type="button"
            onClick={closeDrawer}
            className="min-h-[44px] min-w-[44px] rounded border border-stone-300 px-3 py-1 text-sm font-medium"
          >
            Close
          </button>
        </div>
        <nav aria-label="Mobile navigation" className="mt-4 flex flex-col gap-3">
          {navLinks}
        </nav>
      </dialog>

      <main id="main-content" className="mx-auto max-w-6xl px-4 py-6">
        {children}
      </main>
    </div>
  );
}
