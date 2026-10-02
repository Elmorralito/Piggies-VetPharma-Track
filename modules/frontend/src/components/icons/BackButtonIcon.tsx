/** Circular back control: dark charcoal disc + light rounded left arrow. */

type Props = {
  className?: string;
  title?: string;
};

export function BackButtonIcon({ className, title }: Props) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      className={className}
      aria-hidden={title ? undefined : true}
      role={title ? "img" : undefined}
    >
      {title ? <title>{title}</title> : null}
      <circle cx="16" cy="16" r="16" fill="var(--control, #2f3a35)" />
      <path
        d="M18.25 10.5 12 16l6.25 5.5M12 16h9"
        stroke="var(--control-fg, #f4f7f3)"
        strokeWidth="2.25"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
