import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  confirmPasswordReset,
  fetchCsrfInfo,
  fetchMailbox,
  login,
  register,
  requestPasswordReset,
  verifyEmail,
} from "../../api/auth";
import { ApiError } from "../../api/client";
import { type FieldErrorItem, FormErrorSummary } from "../../components/FormErrorSummary";

export function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextPath = searchParams.get("next") || "/";
  const queryClient = useQueryClient();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [errors, setErrors] = useState<FieldErrorItem[]>([]);
  const [requestId, setRequestId] = useState<string | undefined>();

  const loginMutation = useMutation({
    mutationFn: () => login(email, password),
    onSuccess: async (user) => {
      queryClient.setQueryData(["me"], user);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      navigate(nextPath);
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setRequestId(err.requestId);
        setErrors([{ fieldId: "login-email", label: "Sign in", message: err.message }]);
      }
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const list: FieldErrorItem[] = [];
    if (!email.trim()) list.push({ fieldId: "login-email", label: "Email", message: "Enter your email." });
    if (!password) list.push({ fieldId: "login-password", label: "Password", message: "Enter your password." });
    if (list.length > 0) {
      setErrors(list);
      return;
    }
    setErrors([]);
    loginMutation.mutate();
  };

  return (
    <section className="mx-auto max-w-md space-y-5 rounded-xl border border-stone-200 bg-white p-6">
      <h1 className="text-2xl font-bold text-stone-900">Log in</h1>
      <FormErrorSummary errors={errors} requestId={requestId} />
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div>
          <label htmlFor="login-email" className="block text-sm font-medium text-stone-800">
            Email *
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="username"
            autoCorrect="off"
            autoCapitalize="none"
            spellCheck={false}
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
        </div>

        <div>
          <div className="flex items-center justify-between">
            <label htmlFor="login-password" className="block text-sm font-medium text-stone-800">
              Password *
            </label>
            <button
              type="button"
              aria-pressed={showPw}
              onClick={() => setShowPw((v) => !v)}
              className="text-xs font-medium text-teal-800 underline"
            >
              {showPw ? "Hide password" : "Show password"}
            </button>
          </div>
          <input
            id="login-password"
            type={showPw ? "text" : "password"}
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
        </div>

        <button
          type="submit"
          disabled={loginMutation.isPending}
          className="min-h-[48px] w-full rounded-md bg-teal-700 px-4 py-2.5 text-base font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
        >
          {loginMutation.isPending ? "Signing in..." : "Log in"}
        </button>
      </form>

      <div className="flex justify-between text-sm text-stone-600">
        <Link to="/reset-password" className="text-teal-800 hover:underline">
          Forgot password?
        </Link>
        <Link to="/register" className="text-teal-800 hover:underline">
          Create account
        </Link>
      </div>
    </section>
  );
}

export function RegisterPage() {
  const { data: csrfInfo } = useQuery({ queryKey: ["csrf-info"], queryFn: fetchCsrfInfo });
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [dob, setDob] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [errors, setErrors] = useState<FieldErrorItem[]>([]);
  const [requestId, setRequestId] = useState<string | undefined>();
  const [registeredEmail, setRegisteredEmail] = useState<string>("");

  const regMutation = useMutation({
    mutationFn: () => register({ full_name: fullName, email, date_of_birth: dob, password }),
    onSuccess: (user) => {
      setRegisteredEmail(user.email);
      setErrors([]);
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setRequestId(err.requestId);
        setErrors([{ label: "Registration", message: err.message }]);
      }
    },
  });

  if (csrfInfo && !csrfInfo.testkit_enabled) {
    return (
      <section className="mx-auto max-w-md space-y-4 rounded-xl border border-amber-200 bg-white p-6">
        <h1 className="text-2xl font-bold text-stone-900">Registration disabled</h1>
        <p className="text-sm text-stone-700">
          Public registration is disabled in demo mode. Please sign in with a demo account.
        </p>
        <Link
          to="/login"
          className="inline-block rounded-md bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white"
        >
          Go to log in
        </Link>
      </section>
    );
  }

  if (registeredEmail) {
    return (
      <section className="mx-auto max-w-md space-y-4 rounded-xl border border-emerald-200 bg-white p-6">
        <h1 className="text-2xl font-bold text-emerald-900">Check your mailbox</h1>
        <p className="text-sm text-stone-700">
          We sent a 24-hour verification link to <strong>{registeredEmail}</strong>.
        </p>
        <div className="flex gap-3">
          <Link to="/dev/mailbox" className="rounded bg-teal-700 px-4 py-2 text-sm font-semibold text-white">
            Open dev mailbox
          </Link>
          <Link to="/login" className="rounded border border-stone-300 px-4 py-2 text-sm font-semibold">
            Log in
          </Link>
        </div>
      </section>
    );
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const list: FieldErrorItem[] = [];
    if (!fullName.trim()) list.push({ fieldId: "reg-name", label: "Full name", message: "Enter your full name." });
    if (!email.trim()) list.push({ fieldId: "reg-email", label: "Email", message: "Enter your email." });
    if (!dob) list.push({ fieldId: "reg-dob", label: "Date of birth", message: "Enter your date of birth." });
    if (password.length < 10 || password.length > 64) {
      list.push({
        fieldId: "reg-password",
        label: "Password",
        message: "Password must be 10–64 characters with at least one letter and one digit.",
      });
    }
    if (list.length > 0) {
      setErrors(list);
      return;
    }
    setErrors([]);
    regMutation.mutate();
  };

  return (
    <section className="mx-auto max-w-md space-y-5 rounded-xl border border-stone-200 bg-white p-6">
      <h1 className="text-2xl font-bold text-stone-900">Create account</h1>
      <FormErrorSummary errors={errors} requestId={requestId} />
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div>
          <label htmlFor="reg-name" className="block text-sm font-medium text-stone-800">
            Full name *
          </label>
          <input
            id="reg-name"
            type="text"
            autoComplete="name"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
        </div>

        <div>
          <label htmlFor="reg-email" className="block text-sm font-medium text-stone-800">
            Email *
          </label>
          <input
            id="reg-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
        </div>

        <div>
          <label htmlFor="reg-dob" className="block text-sm font-medium text-stone-800">
            Date of birth (must be 18+) *
          </label>
          <input
            id="reg-dob"
            type="date"
            autoComplete="bday"
            required
            value={dob}
            onChange={(e) => setDob(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
        </div>

        <div>
          <div className="flex items-center justify-between">
            <label htmlFor="reg-password" className="block text-sm font-medium text-stone-800">
              Password *
            </label>
            <button
              type="button"
              aria-pressed={showPw}
              onClick={() => setShowPw((v) => !v)}
              className="text-xs font-medium text-teal-800 underline"
            >
              {showPw ? "Hide password" : "Show password"}
            </button>
          </div>
          <input
            id="reg-password"
            type={showPw ? "text" : "password"}
            autoComplete="new-password"
            aria-describedby="reg-pw-help"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
          />
          <p id="reg-pw-help" className="mt-1 text-xs text-stone-600">
            10–64 characters, including at least one letter and one digit.
          </p>
        </div>

        <button
          type="submit"
          disabled={regMutation.isPending}
          className="min-h-[48px] w-full rounded-md bg-teal-700 px-4 py-2.5 text-base font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
        >
          {regMutation.isPending ? "Creating account..." : "Create account"}
        </button>
      </form>
    </section>
  );
}

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const verifyMutation = useMutation({
    mutationFn: () => verifyEmail(token),
    onSuccess: (user) => {
      setMessage(`Email ${user.email} is now verified! You can log in and book cabins.`);
      setError("");
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : "Verification failed.");
      setMessage("");
    },
  });

  return (
    <section className="mx-auto max-w-md space-y-4 rounded-xl border border-stone-200 bg-white p-6">
      <h1 className="text-2xl font-bold text-stone-900">Verify email</h1>
      {message && (
        <p role="status" className="rounded bg-emerald-50 p-3 text-sm text-emerald-900">
          {message}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-900">
          {error}
        </p>
      )}
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          verifyMutation.mutate();
        }}
      >
        <div>
          <label htmlFor="verify-token" className="block text-sm font-medium text-stone-800">
            Verification token
          </label>
          <input
            id="verify-token"
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={verifyMutation.isPending}
          className="min-h-[44px] w-full rounded-md bg-teal-700 px-4 py-2 text-sm font-semibold text-white"
        >
          Verify email
        </button>
      </form>
    </section>
  );
}

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const initialToken = searchParams.get("token") ?? "";
  const [email, setEmail] = useState("");
  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const reqMutation = useMutation({
    mutationFn: () => requestPasswordReset(email),
    onSuccess: (res) => {
      setMessage(res.message);
      setError("");
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Request failed."),
  });

  const confirmMutation = useMutation({
    mutationFn: () => confirmPasswordReset(token, newPassword),
    onSuccess: (res) => {
      setMessage(res.message);
      setError("");
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Reset failed."),
  });

  return (
    <section className="mx-auto max-w-md space-y-5 rounded-xl border border-stone-200 bg-white p-6">
      <h1 className="text-2xl font-bold text-stone-900">Reset password</h1>
      {message && (
        <p role="status" className="rounded bg-emerald-50 p-3 text-sm text-emerald-900">
          {message}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-900">
          {error}
        </p>
      )}

      {!initialToken ? (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            reqMutation.mutate();
          }}
        >
          <div>
            <label htmlFor="reset-email" className="block text-sm font-medium text-stone-800">
              Account email
            </label>
            <input
              id="reset-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
            />
          </div>
          <button
            type="submit"
            disabled={reqMutation.isPending}
            className="min-h-[44px] w-full rounded-md bg-teal-700 px-4 py-2 text-sm font-semibold text-white"
          >
            Send reset link
          </button>
        </form>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            confirmMutation.mutate();
          }}
        >
          <div>
            <label htmlFor="reset-token" className="block text-sm font-medium text-stone-800">
              Reset token
            </label>
            <input
              id="reset-token"
              type="text"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="reset-new-password" className="block text-sm font-medium text-stone-800">
              New password (10–64 chars, letter + digit)
            </label>
            <input
              id="reset-new-password"
              type="password"
              autoComplete="new-password"
              required
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
            />
          </div>
          <button
            type="submit"
            disabled={confirmMutation.isPending}
            className="min-h-[44px] w-full rounded-md bg-teal-700 px-4 py-2 text-sm font-semibold text-white"
          >
            Update password
          </button>
        </form>
      )}
    </section>
  );
}

export function DevMailboxPage() {
  const [toFilter, setToFilter] = useState("");
  const [testkitToken, setTestkitToken] = useState("");
  const [submittedToken, setSubmittedToken] = useState("");

  const { data: emails, isLoading, isError, error } = useQuery({
    queryKey: ["dev-mailbox", toFilter, submittedToken],
    queryFn: () => fetchMailbox(toFilter, submittedToken),
    enabled: Boolean(submittedToken),
    retry: false,
  });

  return (
    <section className="space-y-5">
      <h1 className="text-2xl font-bold text-stone-900">Dev mailbox</h1>
      <form
        className="flex flex-wrap items-end gap-3 rounded-lg border border-stone-200 bg-white p-4"
        onSubmit={(e) => {
          e.preventDefault();
          setSubmittedToken(testkitToken);
        }}
      >
        <div>
          <label htmlFor="mailbox-token" className="block text-sm font-medium text-stone-800">
            X-Testkit-Token
          </label>
          <input
            id="mailbox-token"
            type="password"
            required
            value={testkitToken}
            onChange={(e) => setTestkitToken(e.target.value)}
            className="mt-1 min-h-[44px] rounded border border-stone-400 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label htmlFor="mailbox-to" className="block text-sm font-medium text-stone-800">
            Filter by recipient (optional)
          </label>
          <input
            id="mailbox-to"
            type="email"
            value={toFilter}
            onChange={(e) => setToFilter(e.target.value)}
            className="mt-1 min-h-[44px] rounded border border-stone-400 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          className="min-h-[44px] rounded bg-teal-700 px-4 py-2 text-sm font-semibold text-white"
        >
          Load emails
        </button>
      </form>

      {isLoading && <p role="status">Loading mailbox...</p>}
      {isError && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-900">
          {error instanceof Error ? error.message : "Could not load mailbox."}
        </p>
      )}
      {emails && (
        <ul className="space-y-3">
          {emails.length === 0 ? (
            <li className="text-sm text-stone-600">No captured emails found.</li>
          ) : (
            emails.map((mail) => (
              <li key={mail.id} className="rounded-lg border border-stone-200 bg-white p-4 text-sm">
                <div className="flex justify-between">
                  <strong>{mail.subject}</strong>
                  <span className="text-xs text-stone-500">{mail.to_email}</span>
                </div>
                <p className="mt-1 text-stone-700">{mail.body_text}</p>
                {mail.action_url && (
                  <Link to={mail.action_url} className="mt-2 inline-block font-semibold text-teal-800 underline">
                    Open link →
                  </Link>
                )}
              </li>
            ))
          )}
        </ul>
      )}
    </section>
  );
}
