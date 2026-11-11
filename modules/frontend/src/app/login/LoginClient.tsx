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
  const [providersReady, setProvidersReady] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);
  const submitLock = useRef(false);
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
    const providersAbort = new AbortController();
    const edgeAbort = new AbortController();
    void fetch("/api/auth/oauth/providers", {
      credentials: "same-origin",
      signal: providersAbort.signal,
    })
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
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setProvidersReady(true);
      });
    void fetch("/api/auth/cognito/edge-status", {
      credentials: "same-origin",
      signal: edgeAbort.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: { edge_session?: boolean } | null) => {
        if (cancelled || body == null) return;
        setEdgeSession(body.edge_session === true);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      providersAbort.abort();
      edgeAbort.abort();
    };
  }, []);

  async function startDirectOAuth(provider: "google" | "github") {
    if (startingProvider || busy) return;
    setStartingProvider(true);
    setError(null);
    try {
      const response = await fetch(`/api/auth/oauth/${provider}/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          tenant_slug: "",
          next: search.get("next"),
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

  async function startCognitoAuthorize(identityProvider: "" | "Google" | "GitHub" = "") {
    if (startingProvider || busy) return;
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
    if (busy || startingProvider) return;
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
    if (submitLock.current || busy || startingProvider) return;
    if (!passwordStep && !mfa) {
      setPasswordStep(true);
      return;
    }
    submitLock.current = true;
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    if (!email) {
      submitLock.current = false;
      setBusy(false);
      return;
    }
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          email,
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
          username: body.username ?? email,
        });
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
      submitLock.current = false;
      setBusy(false);
    }
  }

  const socialAvailable = providers.google || providers.github;
  const showSocial = providersReady && !passwordStep && !mfa && socialAvailable;
  const deskSubtitle =
    providersReady && socialAvailable ? t.login.subtitle : t.login.subtitleEmailOnly;

  return (
    <div className="login-shell">
      <section className="login-hero" aria-label={t.brand}>
        <div className="login-hero__content">
          {/* eslint-disable-next-line @next/next/no-img-element -- static brand mark */}
          <img
            src="/brand/wink-mark.png"
            alt=""
            width={56}
            height={56}
            className="vp-brand-mark vp-brand-mark--lg"
            decoding="async"
          />
          <p className="login-hero__eyebrow">{t.brandEyebrow}</p>
          <h1 className="login-hero__title">{t.brand}</h1>
          <p className="login-hero__slogan">{t.brandSlogan}</p>
          <p className="login-hero__tagline">{t.login.tagline}</p>
        </div>
      </section>

      <section className="login-desk">
        <div className="login-desk__toolbar">
          <LanguageSwitcher compact className="border-line bg-surface-raised" />
        </div>
        {showDirectPortal ? (
          <form
            onSubmit={(event) => void onSubmit(event)}
            className="login-desk__body"
            autoComplete="on"
            aria-busy={busy || startingProvider || undefined}
          >
            <header className="login-desk__header">
              <h2>{t.login.title}</h2>
              <p>{deskSubtitle}</p>
            </header>

            {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

            {edgeSession && providers.cognito && !passwordStep && !mfa ? (
              <div className="login-edge">
                <p>{t.login.edgeSessionBanner}</p>
                <button
                  type="button"
                  disabled={busy || startingProvider}
                  onClick={() => void continueFromEdgeSession()}
                  className="login-edge__action"
                >
                  {busy ? t.login.submitting : t.login.platformPortalContinue}
                </button>
              </div>
            ) : null}

            {showSocial ? (
              <div className="flex flex-col gap-2.5">
                {providers.google ? (
                  <button
                    type="button"
                    disabled={startingProvider || busy}
                    aria-busy={startingProvider || undefined}
                    onClick={() =>
                      void (providers.cognito
                        ? startCognitoAuthorize("Google")
                        : startDirectOAuth("google"))
                    }
                    className="login-social login-social--google"
                  >
                    <GoogleLogo className="h-5 w-5 shrink-0" />
                    <span>{t.login.continueWithGoogle}</span>
                  </button>
                ) : null}
                {providers.github ? (
                  <button
                    type="button"
                    disabled={startingProvider || busy}
                    aria-busy={startingProvider || undefined}
                    onClick={() =>
                      void (providers.cognito
                        ? startCognitoAuthorize("GitHub")
                        : startDirectOAuth("github"))
                    }
                    className="login-social login-social--github"
                  >
                    <GitHubMark className="h-5 w-5 shrink-0" />
                    <span>{t.login.continueWithGithub}</span>
                  </button>
                ) : null}
                <div className="login-or" role="separator" aria-label={t.login.orDivider}>
                  <span>{t.login.orDivider}</span>
                </div>
              </div>
            ) : null}

            <FormField label={t.login.email} description={t.login.emailHelp}>
              <input
                name="email"
                type="email"
                required
                maxLength={320}
                autoComplete="username"
                readOnly={mfa != null || busy}
                className="login-field"
              />
            </FormField>
            {passwordStep && !mfa ? (
              <div className="login-step" key="password-step">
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
                      maxLength={1024}
                      autoComplete="current-password"
                      value={passwordValue}
                      onChange={(event) => setPasswordValue(event.target.value)}
                      disabled={busy}
                      className="login-field pr-11"
                    />
                    <button
                      type="button"
                      tabIndex={0}
                      disabled={busy}
                      className="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-ink-muted transition-colors hover:text-teal-deep focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal disabled:opacity-50"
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
              </div>
            ) : null}

            {mfa ? (
              <div className="login-step" key="mfa-step">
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
                    disabled={busy}
                    className="login-field"
                  />
                </FormField>
              </div>
            ) : null}

            <button
              type="submit"
              disabled={busy || startingProvider}
              aria-busy={busy || undefined}
              className="login-primary"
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
                disabled={busy || startingProvider}
                className="login-back"
              >
                {t.login.back}
              </button>
            ) : null}
          </form>
        ) : (
          <div className="login-desk__body">
            <header className="login-desk__header">
              <h2>{t.login.platformPortalTitle}</h2>
              <p>{t.login.platformPortalGuidance}</p>
            </header>
            {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
            {edgeSession && providers.cognito ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void continueFromEdgeSession()}
                className="login-primary"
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
                  className="login-primary"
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
