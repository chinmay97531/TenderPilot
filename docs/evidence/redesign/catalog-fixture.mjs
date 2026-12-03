import http from 'node:http';
const ids = [
  'a23ab91e-b02f-44bf-8fdb-69595763a51a',
  '3bb43abd-206b-4b4d-91f5-b1658231592f',
  '97602555-9699-4077-b1ab-e9bd8594a24e',
];
const rows = [
  [
    'Supply and installation of rooftop solar systems',
    'Energy',
    'New Delhi',
    'Delhi',
    '4850000.00',
    '97000.00',
  ],
  [
    'IT infrastructure maintenance and support',
    'Information technology',
    'Pune',
    'Maharashtra',
    '2600000.00',
    '52000.00',
  ],
  [
    'Water quality testing and monitoring services',
    'Environmental services',
    'Bengaluru',
    'Karnataka',
    null,
    null,
  ],
].map(([title, category, city, state, estimated_value, emd], i) => ({
  id: ids[i],
  title,
  category,
  city,
  state,
  estimated_value,
  emd,
  reference_number: `QA/2099/B/1020${i + 1}`,
  organization: 'Example procurement office',
  department: 'Example public works department',
  published_on: '2099-01-08',
  closes_at: `2099-01-1${9 - i}T09:00:00Z`,
  status: 'active',
  msme_exemption: null,
  source_key: 'gem',
  source_name: 'GeM',
}));
http
  .createServer((req, res) => {
    const { pathname, searchParams } = new URL(req.url, 'http://localhost');
    res.setHeader('Access-Control-Allow-Origin', '*');
    const write = (status, body) =>
      res.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(body));
    if (pathname.endsWith('/ready') || pathname.endsWith('/health'))
      return write(200, { status: pathname.endsWith('/ready') ? 'ready' : 'ok' });
    if (pathname === '/api/v1/tenders') {
      const q = (searchParams.get('q') || '').toLowerCase();
    if (q === 'qa-invalid') return write(422, { error: 'Invalid test filter' });
    if (q === 'qa-unavailable') return write(503, { error: 'Simulated catalog outage' });
      const items = rows.filter(
        (row) =>
          (row.title + ' ' + row.reference_number).toLowerCase().includes(q) &&
          (!searchParams.get('state') || row.state === searchParams.get('state')),
      );
      return write(200, {
        items,
        total: items.length,
        page: Number(searchParams.get('page') || 1),
        page_size: Number(searchParams.get('page_size') || 20),
      });
    }
    const row = rows.find((row) => pathname === '/api/v1/tenders/' + row.id);
    return row
      ? write(200, {
          ...row,
          external_id: row.reference_number,
          description: 'Illustrative tender for catalog verification.',
          official_url: 'https://bidplus.gem.gov.in/all-bids',
          listing_url: 'https://nicsi.nic.in/nicsi/nicsi-gem-bids/',
          last_synced_at: '2099-01-09T09:00:00Z',
          documents: [{ title: 'Sample bid document', url: 'https://bidplus.gem.gov.in/all-bids' }],
          corrigenda: [],
        })
      : write(404, {});
  })
  .listen(18312, '127.0.0.1');
