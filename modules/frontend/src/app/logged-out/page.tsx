import Link from "next/link";

export default function LoggedOutPage() {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center gap-4 px-6 bg-surface text-ink">
      <p className="text-[11px] tracking-[0.2em] text-teal-deep/80 font-medium">AgroRB</p>
      <h1 className="text-2xl font-bold tracking-tight">Signed out</h1>
      <p className="text-sm text-ink-muted text-center max-w-sm">
        Your session on this app and at the sign-in provider has ended.
      </p>
      <Link
        href="/"
        className="mt-2 inline-flex items-center justify-center rounded-sm bg-teal text-surface-raised px-4 py-2 text-sm font-semibold hover:opacity-95 active:opacity-90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
      >
        Sign in again
      </Link>
    </main>
  );
}
