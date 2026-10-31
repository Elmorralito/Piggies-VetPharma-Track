"use client";

import { FormEvent, useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { EyeIcon } from "@/components/icons/NavIcons";
import { GitHubMark, GoogleLogo } from "@/components/icons/SocialLoginIcons";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";

export default function LoginClient() {
  const router = useRouter();
  const search = useSearchParams();
  const t = useMessages();
  const { locale } = useLocale();
  const passwordId = useId();
  const mfaId = useId();
  const [busy, setBusy] = useState(false);
  const [startingProvider, setStartingProvider] = useState(false);
  const [providers, setProviders] = useState({
    google: false,
    github: false,
    cognito: false,
    direct_portal: true,
  });
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [passwordStep, setPasswordStep] = useState(false);
  const [mfa, setMfa] = useState<{
    session: string;
    challenge: string;
    username: string;
  } | null>(null);
  const [passwordValue, setPasswordValue] = useState("");
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );
  const [edgeSession, setEdgeSession] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);
  const showDirectPortal = providers.direct_portal;

  useEffect(() => {
    const oauthError = search.get("error");
    if (oauthError === "sign_in_failed" || oauthError === "tenant_required") {
      setError({ title: t.login.oauthFailedTitle, guidance: t.login.oauthFailedGuidance });
    }
  }, [search, t]);

  useEffect(() => {
    if (passwordStep) passwordRef.current?.focus();
  }, [passwordStep]);

  useEffect(() => {
    let cancelled = false;
    void fetch("/api/auth/oauth/providers", { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : null))
      .then(
        (
          body: {
            google?: boolean;
            github?: boolean;
            cognito?: boolean;
            direct_portal?: boolean;
          } | null,
        ) => {
          if (cancelled || body == null) return;
          setProviders({
            google: body.google === true,
            github: body.github === true,
            cognito: body.cognito === true,
            direct_portal: body.direct_portal !== false,
          });
        },
      )
      .catch(() => undefined);
    void fetch("/api/auth/cognito/edge-status", { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: { edge_session?: boolean } | null) => {
        if (cancelled || body == null) return;
        setEdgeSession(body.edge_session === true);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  async function startCognitoAuthorize(identityProvider: "" | "Google" | "GitHub" = "") {
    setStartingProvider(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/cognito/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          identity_provider: identityProvider,
          next: search.get("next"),
          lang: locale,
        }),
      });
      const body = (await response.json()) as { authorization_url?: string };
      if (!response.ok || !body.authorization_url) {
        throw new Error("sign-in failed");
      }
      window.location.assign(body.authorization_url);
    } catch {
      setError({ title: t.login.oauthFailedTitle, guidance: t.login.oauthFailedGuidance });
      setStartingProvider(false);
    }
  }

  async function continueFromEdgeSession() {
    if (!edgeSession) {
      setError({ title: t.login.platformPortalTitle, guidance: t.login.platformPortalNoEdge });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/cognito/exchange", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ next: search.get("next") }),
      });
      if (!response.ok) {
        throw new Error("sign-in failed");
      }
      router.replace("/login/select-tenant");
      router.refresh();
    } catch {
      setEdgeSession(false);
      setError({ title: t.login.oauthFailedTitle, guidance: t.login.oauthFailedGuidance });
    } finally {
      setBusy(false);
    }
  }

  function showPassword() {
    setPasswordVisible(true);
  }

  function hidePassword() {
    setPasswordVisible(false);
  }

  function onRevealPointerDown(event: PointerEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    showPassword();
  }

  function onRevealKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      showPassword();
    }
  }

  function onRevealKeyUp(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      hidePassword();
    }
  }

  function backToEmail() {
    setPasswordStep(false);
    setPasswordVisible(false);
    setMfa(null);
    setPasswordValue("");
    const input = passwordRef.current;
    if (input) input.value = "";
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!passwordStep && !mfa) {
      setPasswordStep(true);
      return;
    }
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          email: String(form.get("email") ?? "").trim(),
          password: passwordValue || String(form.get("password") ?? ""),
          next: search.get("next"),
          ...(mfa
            ? {
                mfa_code: String(form.get("mfa_code") ?? "").trim(),
                mfa_session: mfa.session,
                mfa_challenge: mfa.challenge,
              }
            : {}),
        }),
      });
      const body = (await response.json()) as {
        ok?: boolean;
        mfa_required?: boolean;
        mfa_session?: string;
        mfa_challenge?: string;
        username?: string;
        error?: { error_code: string; message: string; details?: Record<string, unknown> };
      };
      if (!response.ok) {
        throw new ApiClientError(response.status, {
          error: {
            error_code: body.error?.error_code ?? "LOGIN_FAILED",
            message: body.error?.message ?? "Login failed",
            details: body.error?.details,
          },
        });
      }
      if (body.mfa_required === true && body.mfa_session && body.mfa_challenge) {
        setMfa({
          session: body.mfa_session,
          challenge: body.mfa_challenge,
          username: body.username ?? String(form.get("email") ?? "").trim(),
        });
        setBusy(false);
        return;
      }
      router.replace("/login/select-tenant");
      router.refresh();
    } catch (err) {
      // Show a sentence. The error code stays in the response for logs, not in the banner.
      if (err instanceof ApiClientError && err.errorCode === "INVALID_CREDENTIALS") {
        setError({
          title: t.errors.invalidCredentials,
          guidance: t.login.credentialsGuidance,
        });
      } else {
        setError({ title: t.login.failedTitle, guidance: t.login.failedGuidance });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.15fr_0.85fr]">
      <section className="relative overflow-hidden px-8 py-12 lg:px-16 lg:py-20 flex flex-col justify-end min-h-[42vh] lg:min-h-screen">
        <div
          aria-hidden
          className="absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse 70% 55% at 15% 20%, rgba(26,95,88,0.18), transparent 60%), radial-gradient(ellipse 50% 40% at 80% 80%, rgba(42,107,69,0.12), transparent 55%)",
          }}
        />
        <div
          aria-hidden
          className="absolute inset-0 opacity-[0.35]"
          style={{
            backgroundImage:
              "repeating-linear-gradient(90deg, transparent, transparent 22px, rgba(18,28,24,0.035) 22px, rgba(18,28,24,0.035) 23px), repeating-linear-gradient(0deg, transparent, transparent 22px, rgba(18,28,24,0.035) 22px, rgba(18,28,24,0.035) 23px)",
          }}
        />
        <div className="relative max-w-xl vp-page">
          {/* eslint-disable-next-line @next/next/no-img-element -- static brand mark */}
          <img
            src="/brand/wink-mark.png"
            alt=""
            width={56}
            height={56}
            className="vp-brand-mark vp-brand-mark--lg"
            decoding="async"
          />
          <p className="mt-5 text-sm tracking-[0.2em] text-teal-deep font-medium">{t.brandEyebrow}</p>
          <h1 className="mt-4 text-5xl sm:text-6xl font-bold text-ink leading-[0.92] tracking-tight">
            {t.brand}
          </h1>
          <p className="mt-3 text-base text-teal-deep/90 italic max-w-md leading-snug">{t.brandSlogan}</p>
          <p className="mt-5 text-lg text-ink-muted max-w-md leading-relaxed">{t.login.tagline}</p>
        </div>
      </section>

      <section className="relative flex h-dvh flex-col overflow-y-auto bg-surface-raised/95 border-l border-line px-8 py-10 lg:px-14 shadow-[-12px_0_40px_-24px_rgba(18,28,24,0.25)]">
        <div className="absolute right-8 top-8 z-10 lg:right-14">
          <LanguageSwitcher compact className="border-line bg-surface-raised shadow-sm" />
        </div>
        {showDirectPortal ? (
        <form
          onSubmit={(event) => void onSubmit(event)}
          className="my-auto w-full max-w-md mx-auto space-y-5 vp-page"
          autoComplete="on"
        >
          <header className="space-y-2 pr-12">
            <h2 className="text-2xl font-bold text-ink tracking-tight">{t.login.title}</h2>
            <p className="text-sm text-ink-muted leading-relaxed">{t.login.subtitle}</p>
          </header>

          {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

          {edgeSession && providers.cognito && !passwordStep && !mfa ? (
            <div className="space-y-2 border border-line bg-surface px-3 py-3">
              <p className="text-sm text-ink-muted">{t.login.edgeSessionBanner}</p>
              <button
                type="button"
                disabled={busy}
                onClick={() => void continueFromEdgeSession()}
                className="w-full border border-teal text-teal-deep px-4 py-2.5 text-sm font-semibold disabled:opacity-60"
              >
                {busy ? t.login.submitting : t.login.platformPortalContinue}
              </button>
            </div>
          ) : null}

          <FormField label={t.login.email} description={t.login.emailHelp}>
            <input
              name="email"
              type="email"
              required
              autoComplete="username"
              readOnly={mfa != null}
              className="w-full border border-line bg-surface px-3 py-2.5"
            />
          </FormField>
          {passwordStep && !mfa ? (
          <FormField
            label={t.login.password}
            description={t.login.passwordHelp}
            controlId={passwordId}
          >
            <div className="relative">
              <input
                ref={passwordRef}
                id={passwordId}
                name="password"
                type={passwordVisible ? "text" : "password"}
                required
                autoComplete="current-password"
                value={passwordValue}
                onChange={(event) => setPasswordValue(event.target.value)}
                className="w-full border border-line bg-surface px-3 py-2.5 pr-11"
              />
              <button
                type="button"
                tabIndex={0}
                className="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-ink-muted transition-colors hover:text-teal-deep focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal"
                aria-label={t.login.showPasswordHold}
                aria-pressed={passwordVisible}
                onPointerDown={onRevealPointerDown}
                onPointerUp={hidePassword}
                onPointerCancel={hidePassword}
                onLostPointerCapture={hidePassword}
                onKeyDown={onRevealKeyDown}
                onKeyUp={onRevealKeyUp}
                onBlur={hidePassword}
              >
                <EyeIcon className="h-5 w-5" />
              </button>
            </div>
          </FormField>
          ) : null}

          {mfa ? (
            <FormField label={t.login.mfaTitle} description={t.login.mfaGuidance} controlId={mfaId}>
              <input
                id={mfaId}
                name="mfa_code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                pattern="[0-9]{6}"
                maxLength={8}
                className="w-full border border-line bg-surface px-3 py-2.5"
              />
            </FormField>
          ) : null}

          <button
            type="submit"
            disabled={busy || startingProvider}
            className="w-full bg-teal text-surface-raised px-4 py-3 font-semibold disabled:opacity-60"
          >
            {busy
              ? t.login.submitting
              : mfa
                ? t.login.mfaSubmit
                : passwordStep
                  ? t.login.submit
                  : t.login.continue}
          </button>
          {passwordStep || mfa ? (
            <button
              type="button"
              onClick={backToEmail}
              className="w-full text-sm font-semibold text-ink-muted"
            >
              {t.login.back}
            </button>
          ) : null}

          {!passwordStep && !mfa && (providers.google || providers.github) ? (
            <div className="space-y-3">
              <p className="text-center text-sm text-ink-muted">{t.login.orDivider}</p>
              {providers.google ? (
                <button
                  type="button"
                  disabled={startingProvider}
                  onClick={() => void startCognitoAuthorize("Google")}
                  className="flex w-full items-center justify-center gap-3 border border-[#747775] bg-white px-4 py-3 font-semibold text-[#1F1F1F] transition-colors hover:bg-[#F7F8F8] focus:outline-none focus-visible:ring-2 focus-visible:ring-teal disabled:opacity-60"
                >
                  <GoogleLogo className="h-5 w-5 shrink-0" />
                  <span>{t.login.continueWithGoogle}</span>
                </button>
              ) : null}
              {providers.github ? (
                <button
                  type="button"
                  disabled={startingProvider}
                  onClick={() => void startCognitoAuthorize("GitHub")}
                  className="flex w-full items-center justify-center gap-3 border border-[#24292F] bg-[#24292F] px-4 py-3 font-semibold text-white transition-colors hover:bg-[#32383F] focus:outline-none focus-visible:ring-2 focus-visible:ring-teal disabled:opacity-60"
                >
                  <GitHubMark className="h-5 w-5 shrink-0" />
                  <span>{t.login.continueWithGithub}</span>
                </button>
              ) : null}
            </div>
          ) : null}
        </form>
        ) : (
        <div className="my-auto w-full max-w-md mx-auto space-y-5 vp-page">
          <header className="space-y-2 pr-12">
            <h2 className="text-2xl font-bold text-ink tracking-tight">{t.login.platformPortalTitle}</h2>
            <p className="text-sm text-ink-muted leading-relaxed">{t.login.platformPortalGuidance}</p>
          </header>
          {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
          {edgeSession && providers.cognito ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void continueFromEdgeSession()}
              className="w-full bg-teal text-surface-raised px-4 py-3 font-semibold disabled:opacity-60"
            >
              {busy ? t.login.submitting : t.login.platformPortalContinue}
            </button>
          ) : providers.cognito ? (
            <>
              <ErrorPanel
                title={t.login.platformPortalTitle}
                guidance={t.login.platformPortalNoEdge}
              />
              <button
                type="button"
                disabled={startingProvider}
                onClick={() => void startCognitoAuthorize("")}
                className="w-full bg-teal text-surface-raised px-4 py-3 font-semibold disabled:opacity-60"
              >
                {startingProvider ? t.login.submitting : t.login.platformPortalHostedUi}
              </button>
            </>
          ) : (
            <ErrorPanel
              title={t.login.platformPortalTitle}
              guidance={t.login.platformPortalNoEdge}
            />
          )}
        </div>
        )}
      </section>
    </div>
  );
}
