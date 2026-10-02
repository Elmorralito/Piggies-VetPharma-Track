import { redirect } from "next/navigation";

type SearchParams = Record<string, string | string[] | undefined>;

type Props = {
  searchParams: Promise<SearchParams>;
};

/** Legacy Balance route — home is now the dashboard/report. */
export default async function CountsRedirectPage({ searchParams }: Props) {
  const params = await searchParams;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (typeof value === "string") query.set(key, value);
    else if (Array.isArray(value)) {
      for (const entry of value) query.append(key, entry);
    }
  }
  const qs = query.toString();
  redirect(qs ? `/?${qs}` : "/");
}
