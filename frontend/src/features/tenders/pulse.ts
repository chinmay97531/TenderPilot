import { listTenders, readOverview } from './catalog-api';

export async function readPulse(now = new Date()) {
  const day = (offset: number) =>
    new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata' }).format(
      new Date(now.getTime() + offset * 86400000),
    );
  const active = 'status=active';
  const recent = 'imported_from=' + day(-6) + '&imported_to=' + day(0) + '&sort=imported';
  const closing = active + '&closing_from=' + day(0) + '&closing_to=' + day(6);
  const count = async (query: string) =>
    (await listTenders(new URLSearchParams(query + '&page_size=1')).catch(() => null))?.total;
  const [overview, open, fresh, soon, latest] = await Promise.all([
    readOverview().catch(() => null),
    count(active),
    count(recent),
    count(closing),
    listTenders(new URLSearchParams('sort=imported&page_size=4')).catch(() => null),
  ]);
  return {
    metrics: [
      { label: 'Active tenders', value: open, query: active },
      { label: 'Imported · last 7 days', value: fresh, query: recent },
      { label: 'Closing · next 7 days', value: soon, query: closing },
    ],
    freshness: overview?.freshness,
    total: overview?.total,
    categories: overview?.categories.length ? overview.categories : overview?.departments,
    breakdown: overview?.categories.length ? 'Top categories' : 'Top departments',
    items: latest?.items.map(({ id, title, department, organization, source_name, closes_at }) => ({
      id,
      title,
      buyer: organization || department || source_name,
      closes_at,
    })),
  };
}
export type Pulse = Awaited<ReturnType<typeof readPulse>>;
