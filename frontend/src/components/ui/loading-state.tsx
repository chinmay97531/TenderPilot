export function LoadingState({ label, layout = 'rows' }: { label: string; layout?: string }) {
  const dashboard = ['workspace', 'dashboard'].includes(layout);
  const cards = ['recommendations', 'saved-tenders', 'tenders', 'engineering'].includes(layout);
  const split = ['settings', 'onboarding', 'eligibility', 'bid-preparation', 'document'].includes(
    layout,
  );
  const compact = ['summary', 'api'].includes(layout);
  return (
    <div role="status" aria-busy="true" className="grid w-full min-w-0 gap-4">
      <span className="sr-only">{label}</span>
      {!compact && <span aria-hidden className="ghost-line h-8 w-2/5" />}
      {(dashboard || layout === 'deadlines') && (
        <div aria-hidden className="metric-row">
          {Array.from({ length: 4 }, (_, i) => (
            <div key={i} className="pane h-24">
              <div className="ghost-line h-10 w-1/2" />
            </div>
          ))}
        </div>
      )}
      <div
        aria-hidden
        className={
          cards
            ? 'opportunities'
            : split
              ? 'split-pane'
              : dashboard
                ? 'overview-grid'
                : 'grid gap-3'
        }
      >
        {Array.from({ length: cards || dashboard ? 6 : split ? 2 : 1 }, (_, i) => (
          <div
            className={'pane grid content-start gap-4 ' + (layout === 'document' ? 'min-h-96' : '')}
            key={i}
          >
            {(cards || dashboard) && <div className="ghost-line h-20 w-24" />}
            {Array.from(
              { length: compact ? 1 : cards || dashboard ? 2 : split ? 6 : 5 },
              (_, j) => (
                <div key={j} className="flex items-center gap-3">
                  {!cards && !compact && <span className="ghost-line size-10" />}
                  <div className="grid flex-1 gap-2">
                    <span className="ghost-line h-4 w-4/5" />
                    <span className="ghost-line h-3 w-1/2" />
                  </div>
                </div>
              ),
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
